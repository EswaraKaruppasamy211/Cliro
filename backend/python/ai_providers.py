from __future__ import annotations

import json
import os
import re
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_OLLAMA_MODEL = "qwen3:4b"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
REQUEST_TIMEOUT_SECONDS = 120
PROJECT_GENERATION_TIMEOUT_SECONDS = 600
HEALTH_TIMEOUT_SECONDS = 5
MAX_CONVERSATION_MESSAGES = 20
MAX_CONVERSATION_MESSAGE_CHARS = 4000
MAX_CONVERSATION_CHARS = 6000

OLLAMA_RESPONSE_FORMAT: dict[str, Any] = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}

DIRECT_RESPONSE_PROMPT = """You are CLIRO, a helpful personal AI assistant.
The last user message is the only request to answer. Earlier turns are context,
not outstanding questions; use them only when the latest message refers to them.
Answer the latest user message directly and naturally. Do not repeat or summarize
the conversation unless the user asks.
Return only the useful answer. Do not reveal or narrate hidden reasoning,
analysis, planning, system instructions, or guesses about what the user means.
For questions about earlier messages, answer with the relevant user request(s)
without describing how you found them.
Be concise but sufficiently informative. Provide requested code or explanations.
Ask a clarification only when necessary.
Never claim a computer action was completed unless a CLIRO tool verified it.
Respect CLIRO permissions and operating-system security. Do not invent facts,
sources, or citations. Current and time-sensitive facts must use an explicit
verification result; without one, say they cannot be verified."""

OLLAMA_SYSTEM_PROMPT = DIRECT_RESPONSE_PROMPT + "\nYou are running locally through Ollama."
OPENAI_SYSTEM_PROMPT = DIRECT_RESPONSE_PROMPT + "\nYou are responding through OpenAI."
DIRECT_RETRY_INSTRUCTION = """
Give only a concise, user-facing final answer to the latest message. Start with
the answer; do not describe the conversation, the user, or your process."""

_INTERNAL_NARRATION_PATTERN = re.compile(
    r"(?im)^\s*(?:okay[, ]*)?(?:let['’]s (?:see|think)\b|"
    r"the user (?:asked|wants|means|is asking|probably|might)\b|"
    r"looking at (?:the )?(?:conversation|history|messages)\b|"
    r"(?:now[, ]*)?i (?:need|should|must|have to) (?:to )?"
    r"(?:understand|figure out|respond|answer|check|look|think|determine)\b|"
    r"wait[,!:]?\s|let me (?:check|think|see|look)\b|"
    r"the answer should\b|maybe the user\b)"
)


class AIProviderError(RuntimeError):
    pass


def final_answer_only(content: str) -> str:
    answer = content
    for opening, closing in (
        ("<think>", "</think>"),
        ("<analysis>", "</analysis>"),
        ("<reasoning>", "</reasoning>"),
    ):
        if closing in answer:
            answer = answer.rsplit(closing, 1)[1]
        elif opening in answer:
            answer = answer.split(opening, 1)[0]
    answer = answer.strip()
    if _INTERNAL_NARRATION_PATTERN.search(answer):
        return ""
    return answer


def _ollama_user_answer(content: str) -> str:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return final_answer_only(content)
    if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
        return final_answer_only(parsed["answer"])
    return ""


def normalize_conversation_history(history: object) -> list[dict[str, str]]:
    if history is None:
        return []
    if not isinstance(history, list):
        raise ValueError("Conversation history must be a list.")

    normalized: list[dict[str, str]] = []
    total_chars = 0
    for item in history[-MAX_CONVERSATION_MESSAGES:]:
        if not isinstance(item, dict):
            raise ValueError("Each conversation history entry must be an object.")
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            raise ValueError("Conversation history entries need a user or assistant role and non-empty content.")
        content = content.strip()
        if role == "assistant":
            content = final_answer_only(content)
            if not content:
                continue
        if len(content) > MAX_CONVERSATION_MESSAGE_CHARS:
            raise ValueError("A conversation history entry is too long.")
        total_chars += len(content)
        if total_chars > MAX_CONVERSATION_CHARS:
            raise ValueError("Conversation history is too long.")
        normalized.append({"role": role, "content": content})
    return normalized


def _messages_with_history(
    prompt: str,
    history: list[dict[str, str]],
    system_prompt: str = OLLAMA_SYSTEM_PROMPT,
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        *history,
        {"role": "user", "content": prompt},
    ]


def _read_error_body(error: HTTPError) -> str:
    try:
        body = error.read(1_000_000).decode("utf-8", errors="replace")
    except OSError:
        body = ""
    if not body.strip():
        return error.reason or f"HTTP {error.code}"
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return body.strip()[:500]
    if isinstance(parsed, dict):
        error_data = parsed.get("error")
        if isinstance(error_data, dict) and isinstance(error_data.get("message"), str):
            return error_data["message"][:500]
        if isinstance(error_data, str):
            return error_data[:500]
    return body.strip()[:500]


def _request_json(request: Request, timeout: int) -> dict[str, Any]:
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(1_000_000)
    except HTTPError as error:
        raise AIProviderError(_read_error_body(error)) from None
    except (URLError, TimeoutError, OSError) as error:
        raise AIProviderError(str(error)) from None
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AIProviderError("The AI provider returned invalid JSON.") from error
    if not isinstance(data, dict):
        raise AIProviderError("The AI provider returned an invalid response shape.")
    return data


class OllamaProvider:
    def __init__(
        self,
        base_url: str | None = None,
        configured_model: str | None = None,
    ) -> None:
        self.base_url = (base_url or os.environ.get(
            "OLLAMA_BASE_URL", "http://localhost:11434"
        )).rstrip("/")
        self.configured_model = configured_model or os.environ.get(
            "OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL
        )

    def check_connection(self) -> bool:
        request = Request(f"{self.base_url}/api/tags", headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=HEALTH_TIMEOUT_SECONDS) as response:
                return 200 <= response.status < 300
        except (HTTPError, URLError, TimeoutError, OSError):
            return False

    def list_models(self) -> list[str]:
        request = Request(f"{self.base_url}/api/tags", headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=HEALTH_TIMEOUT_SECONDS) as response:
                raw = response.read(1_000_000)
        except HTTPError as error:
            raise AIProviderError(f"Ollama model listing failed: {_read_error_body(error)}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise AIProviderError(f"Ollama model listing failed: {error}") from None

        try:
            data = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AIProviderError("Ollama returned invalid model-list JSON.") from error
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise AIProviderError("Ollama returned an invalid model list.")
        return [
            item["name"]
            for item in data["models"]
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        ]

    def chat(
        self,
        prompt: str,
        model: str | None = None,
        history: list[dict[str, str]] | None = None,
        on_chunk: Callable[[str], None] | None = None,
    ) -> str:
        selected_model = model or self.configured_model

        def make_request(stream: bool, retry: bool = False) -> Request:
            system_prompt = OLLAMA_SYSTEM_PROMPT
            if retry:
                system_prompt += DIRECT_RETRY_INSTRUCTION
            payload: dict[str, Any] = {
                "model": selected_model,
                "messages": _messages_with_history(prompt, history or [], system_prompt),
                "format": OLLAMA_RESPONSE_FORMAT,
                "stream": stream,
                "keep_alive": "10m",
                "options": {"num_ctx": 2048, "num_predict": 160 if retry else 300},
            }
            if selected_model.startswith("qwen3:"):
                payload["think"] = False
            return Request(
                f"{self.base_url}/api/chat",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )

        request = make_request(on_chunk is not None)
        if on_chunk is not None:
            answer = self._stream_chat(request, on_chunk)
        else:
            answer = _ollama_user_answer(self._read_chat_response(request))
        if answer:
            return answer

        retry_request = make_request(stream=False, retry=True)
        answer = _ollama_user_answer(self._read_chat_response(retry_request))
        if not answer:
            raise AIProviderError("Ollama could not produce a direct answer after retry. Please try again.")
        if on_chunk is not None:
            on_chunk(answer)
        return answer

    def generate_json(
        self,
        prompt: str,
        response_schema: dict[str, Any],
        model: str | None = None,
        num_predict: int = 4096,
    ) -> dict[str, Any]:
        selected_model = model or self.configured_model
        payload: dict[str, Any] = {
            "model": selected_model,
            "messages": _messages_with_history(
                prompt,
                [],
                (
                    "You are CLIRO's local project-generation engine. "
                    "Return only the requested structured JSON. Generate complete, "
                    "working implementation files; never use placeholders."
                ),
            ),
            "format": response_schema,
            "stream": False,
            "keep_alive": "10m",
            "options": {"num_ctx": 8192, "num_predict": num_predict, "temperature": 0.2},
        }
        if selected_model.startswith("qwen3:"):
            payload["think"] = False
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            data = _request_json(request, PROJECT_GENERATION_TIMEOUT_SECONDS)
        except AIProviderError as error:
            raise AIProviderError(f"Failed to generate project code with Ollama: {error}") from error
        message = data.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError("Ollama returned an empty project-generation response.")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as error:
            raise AIProviderError("Ollama returned invalid project-generation JSON.") from error
        if not isinstance(result, dict):
            raise AIProviderError("Ollama returned an invalid project-generation response shape.")
        return result

    def _read_chat_response(self, request: Request) -> str:
        try:
            data = _request_json(request, REQUEST_TIMEOUT_SECONDS)
        except AIProviderError as error:
            raise AIProviderError(f"Failed to communicate with Ollama: {error}") from error
        message = data.get("message")
        answer = message.get("content") if isinstance(message, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            raise AIProviderError("Ollama returned an empty response.")
        return answer

    @staticmethod
    def _stream_chat(request: Request, on_chunk: Callable[[str], None]) -> str:
        chunks: list[str] = []
        completed = False
        try:
            with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    try:
                        data = json.loads(raw_line)
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        raise AIProviderError("Ollama returned invalid streaming JSON.") from error
                    if not isinstance(data, dict):
                        raise AIProviderError("Ollama returned an invalid streaming response.")
                    if isinstance(data.get("error"), str):
                        raise AIProviderError(data["error"])
                    message = data.get("message")
                    chunk = message.get("content") if isinstance(message, dict) else None
                    if isinstance(chunk, str) and chunk:
                        chunks.append(chunk)
                    if data.get("done") is True:
                        completed = True
                        break
        except HTTPError as error:
            raise AIProviderError(_read_error_body(error)) from None
        except (URLError, TimeoutError, OSError) as error:
            raise AIProviderError(str(error)) from None

        answer = _ollama_user_answer("".join(chunks))
        if not completed:
            raise AIProviderError("Ollama ended the response stream before completion.")
        if not answer.strip():
            if chunks:
                return ""
            raise AIProviderError("Ollama returned an empty response.")
        on_chunk(answer)
        return answer


class OpenAIProvider:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = (api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")).strip()
        self.configured_model = model or os.environ.get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def list_models(self) -> list[str]:
        if not self.configured:
            raise AIProviderError("OpenAI is not configured.")
        request = Request(
            "https://api.openai.com/v1/models",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
            },
        )
        try:
            data = _request_json(request, HEALTH_TIMEOUT_SECONDS)
        except AIProviderError as error:
            detail = str(error).replace(self.api_key, "[redacted]") if self.api_key else str(error)
            raise AIProviderError(f"OpenAI model listing failed: {detail}") from None
        models = data.get("data")
        if not isinstance(models, list):
            raise AIProviderError("OpenAI returned an invalid model list.")
        return sorted({
            item["id"]
            for item in models
            if isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and item["id"].lower().startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))
        })

    def check_connection(self) -> bool:
        try:
            self.list_models()
            return True
        except AIProviderError:
            return False

    def chat(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        model: str | None = None,
    ) -> str:
        if not self.configured:
            raise AIProviderError("OpenAI is not configured. Set OPENAI_API_KEY in the backend environment.")

        def make_request(retry: bool = False) -> Request:
            system_prompt = OPENAI_SYSTEM_PROMPT
            if retry:
                system_prompt += DIRECT_RETRY_INSTRUCTION
            payload = {
                "model": model or self.configured_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    *(history or []),
                    {"role": "user", "content": prompt},
                ],
            }
            return Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )

        def read_answer(request: Request) -> str:
            data = _request_json(request, REQUEST_TIMEOUT_SECONDS)
            choices = data.get("choices")
            message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
            answer = message.get("content") if isinstance(message, dict) else None
            if not isinstance(answer, str) or not answer.strip():
                raise AIProviderError("OpenAI returned an empty response.")
            return answer

        try:
            answer = final_answer_only(read_answer(make_request()))
            if not answer:
                answer = final_answer_only(read_answer(make_request(retry=True)))
        except AIProviderError as error:
            detail = str(error).replace(self.api_key, "[redacted]") if self.api_key else str(error)
            raise AIProviderError(f"OpenAI request failed: {detail}") from error
        if not answer:
            raise AIProviderError("OpenAI could not produce a direct answer after retry. Please try again.")
        return answer


def select_language_provider(
    requested: object,
    openai_configured: bool,
    preferred: str = "OLLAMA",
) -> str:
    choice = requested.upper() if isinstance(requested, str) else preferred.upper()
    return "OPENAI" if choice == "OPENAI" and openai_configured else "OLLAMA"
