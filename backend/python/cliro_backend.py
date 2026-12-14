from __future__ import annotations

from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from datetime import datetime, timedelta
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from ai_providers import (
    AIProviderError,
    OllamaProvider,
    OpenAIProvider,
    normalize_conversation_history,
    select_language_provider,
)
from backend_environment import load_backend_environment
from computer_action_planner import authorize_computer_action_plan, plan_computer_action
from computer_action_runtime import execute_computer_action_plan, open_project_in_vscode
from cliro_datetime import answer_local_datetime
from permission_engine import PermissionEngine, PermissionLevel, ToolAction, required_permission
from query_router import (
    is_current_fact_query,
    is_network_query,
    is_openai_founder_query,
    is_process_query,
    is_system_info_query,
    is_tamil_nadu_cm_query,
    should_use_legacy_route,
)
from system_tools import (
    get_extended_system_details,
    get_network_status_answer,
    get_running_processes_answer,
    get_system_info_answer,
    get_system_status,
)
from project_workspace import (
    ProjectWorkspaceError,
    analyze_project_file,
    analyze_project,
    assistant_context,
    get_project,
    get_projects_root,
    list_projects,
    open_project,
    open_registered_project,
    read_project_file,
)
from project_generator import (
    ProjectGenerationError,
    create_project_plan,
    generate_and_create_project,
)


load_backend_environment()

HOST = "127.0.0.1"
PORT = int(os.environ.get("CLIRO_PYTHON_API_PORT", "3001"))
_TAMIL_NADU_MINISTERS_URL = "https://www.tn.gov.in/minister_list.php"
_ALLOWED_ORIGIN = re.compile(r"^https?://(?:localhost|127\.0\.0\.1|\[::1\]):\d+$")
_OLLAMA_PROVIDER = OllamaProvider()
_OPENAI_PROVIDER = OpenAIProvider()
_PERMISSION_ENGINE = PermissionEngine()
_PENDING_PROJECT_APPROVALS: dict[str, dict[str, Any]] = {}
_GESTURE_ACTION_PLANS = {
    "OPEN_ANTIGRAVITY": {"actions": [{"type": "OPEN_APPLICATION", "application": "Antigravity"}]},
    "VOLUME_UP": {"actions": [{"type": "PRESS_KEY", "key": "VOLUME_UP"}]},
    "VOLUME_DOWN": {"actions": [{"type": "PRESS_KEY", "key": "VOLUME_DOWN"}]},
    "MINIMIZE_WINDOWS": {"actions": [{"type": "MINIMIZE_ALL_WINDOWS"}]},
    "LOCK_SCREEN": {"actions": [{"type": "LOCK_WORKSTATION"}]},
}


def _detect_project_template(prompt: str) -> str:
    lowered = prompt.lower()
    if re.search(r"\bjava\b", lowered):
        return "java"
    if re.search(r"\breact\b", lowered):
        return "react"
    if re.search(r"\btypescript\b|\bts\b", lowered):
        return "typescript"
    if re.search(r"\bnode(?:\.?js)?\b", lowered):
        return "node"
    if re.search(r"\bpython\b|\bpy\b", lowered):
        return "python"
    if re.search(
        r"\b(?:html|css|js|javascript|web(?:site|page|app)?|online|food|restaurant|meal|menu|delivery|takeaway|takeout|frontend|ui|calculator|wireframe|task\s+manager|task\s+(?:tracker|planner|list)|daily\s+tasks?|to[\s-]?do(?:\s+list)?)\b",
        lowered,
    ):
        return "html"
    return "basic"


def _derive_project_name(prompt: str, template: str) -> str:
    named = re.search(
        r"\b(?:called|named)\s+[\"']?([A-Za-z0-9][A-Za-z0-9 _.-]{1,40})[\"']?",
        prompt,
        re.IGNORECASE,
    )
    if named:
        raw = named.group(1).strip()
        raw = re.split(r"\b(?:using|with|in|on|for)\b", raw, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        cleaned = re.sub(r"[^A-Za-z0-9_-]+", "-", raw).strip("-")
        if cleaned:
            return cleaned[:48]

    topic = re.search(
        r"\b(?:for|to\s+build|to\s+create|about)\s+(?:a|an|the)?\s*([A-Za-z0-9][A-Za-z0-9 _-]{1,36})",
        prompt,
        re.IGNORECASE,
    )
    if topic:
        raw = topic.group(1).strip()
        raw = re.split(r"\b(?:in\s+local|in\s+e:|using|with|and\s+create)\b", raw, maxsplit=1, flags=re.IGNORECASE)[0].strip()
        words = [re.sub(r"[^A-Za-z0-9]", "", w).capitalize() for w in raw.split()[:3]]
        candidate = "".join(w for w in words if w)
        if candidate:
            return f"{candidate[:36]}-Project"

    return f"CLIRO-{template.capitalize()}-{uuid4().hex[:6]}"


def _parse_project_creation_request(prompt: str) -> dict[str, str] | None:
    normalized = " ".join(prompt.strip().split())
    if not normalized:
        return None
    if re.search(r"\b(?:run|test|build|analy[sz]e|open|delete|remove)\b", normalized, re.IGNORECASE) and not re.search(
        r"\b(?:create|make|generate|new|scaffold|setup|set up)\b.{0,40}\bproject\b",
        normalized,
        re.IGNORECASE,
    ):
        return None
    matches = re.search(
        r"\b(?:create|make|new|start|build|generate|scaffold|set\s*up)\b.{0,45}\b(?:project|folder|wireframe|website|web\s+app|application|app|task\s+manager|daily\s+tasks?|to[\s-]?do(?:\s+list)?)\b",
        normalized,
        re.IGNORECASE,
    )
    if not matches:
        return None
    template = _detect_project_template(normalized)
    name = _derive_project_name(normalized, template)
    return {
        "name": name,
        "template": template,
        "description": normalized,
    }


class _MinisterHeadingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.headings: list[str] = []
        self._inside_heading = False
        self._heading_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag == "h4":
            self._inside_heading = True
            self._heading_parts = []

    def handle_data(self, data: str) -> None:
        if self._inside_heading:
            self._heading_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "h4" and self._inside_heading:
            heading = " ".join(" ".join(self._heading_parts).split())
            if heading:
                self.headings.append(heading)
            self._inside_heading = False


def _current_tamil_nadu_cm_result() -> dict[str, object]:
    verified_at = datetime.now().astimezone().isoformat()
    request = Request(
        _TAMIL_NADU_MINISTERS_URL,
        headers={"User-Agent": "CLIRO/1.0"},
    )
    try:
        with urlopen(request, timeout=8) as response:
            page = response.read(1_000_000).decode("utf-8", errors="replace")
    except (URLError, TimeoutError, OSError):
        return {
            "type": "CURRENT_FACT_UNAVAILABLE",
            "message": "I couldn't reach the official Tamil Nadu Council of Ministers page, so I can't verify the current Chief Minister.",
            "verifiedAt": verified_at,
            "provider": "PYTHON_POLICY",
        }

    parser = _MinisterHeadingParser()
    parser.feed(page)
    for index, heading in enumerate(parser.headings[1:], start=1):
        if heading.casefold() in {"honourable chief minister", "honorable chief minister"}:
            name = parser.headings[index - 1]
            answer = f"{name} is the Chief Minister of Tamil Nadu."
            return {
                "type": "VERIFIED_FACT",
                "answer": answer,
                "response": answer,
                "source": {
                    "title": "Tamil Nadu Government - Council of Ministers",
                    "url": _TAMIL_NADU_MINISTERS_URL,
                    "provider": "Government of Tamil Nadu",
                },
                "verifiedAt": verified_at,
                "provider": "PYTHON_VERIFIED_SOURCE",
            }

    return {
        "type": "CURRENT_FACT_UNAVAILABLE",
        "message": "The official Tamil Nadu Council of Ministers page didn't identify a Chief Minister, so I can't verify the current office holder.",
        "verifiedAt": verified_at,
        "provider": "PYTHON_POLICY",
    }


class ChatRequestError(ValueError):
    pass


class CliroHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CLIRO-Python"

    def do_OPTIONS(self) -> None:
        if not self._check_origin():
            return
        origin = self.headers.get("Origin")
        self.send_response(204)
        self._add_cors_headers(origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if not self._check_origin():
            return
        route = urlsplit(self.path).path
        if route == "/api/status":
            if not self._has_safe_read_permission("readSystemStatus"):
                self._send_json(403, {"error": "Permission denied to read system status."})
                return
            self._send_json(200, get_system_status())
            return
        if route == "/api/system/details":
            if not self._has_safe_read_permission("readSystemStatus"):
                self._send_json(403, {"error": "Permission denied to read extended system details."})
                return
            self._send_json(200, get_extended_system_details())
            return
        if route == "/api/python/health":
            self._send_json(200, {"status": "online", "runtime": "python"})
            return
        if route == "/api/projects":
            if not self._has_safe_read_permission("listUserProjects"):
                self._send_json(403, {"error": "Permission denied to list projects."})
                return
            self._send_json(200, {"projects": list_projects()})
            return
        if route.startswith("/api/projects/") and route.count("/") >= 3:
            if not self._has_safe_read_permission("readUserProject"):
                self._send_json(403, {"error": "Permission denied to read this project."})
                return
            project_id = route.split("/")[3]
            if route.endswith("/"):
                route = route[:-1]
            if route == f"/api/projects/{project_id}":
                try:
                    self._send_json(200, open_registered_project(project_id))
                except ProjectWorkspaceError as error:
                    self._send_json(error.status_code, {"error": str(error)})
                return
            if route == f"/api/projects/{project_id}/file":
                query = parse_qs(urlsplit(self.path).query)
                relative_path = query.get("path", [None])[0]
                try:
                    self._send_json(200, read_project_file(project_id, relative_path))
                except ProjectWorkspaceError as error:
                    self._send_json(error.status_code, {"error": str(error)})
                return
        if route == "/api/ai/connection":
            if not self._has_safe_read_permission("readAiConnection"):
                self._send_json(403, {"error": "Permission denied to read AI connection status."})
                return
            self._send_json(200, {
                "connected": _OLLAMA_PROVIDER.check_connection(),
                "configuredModel": _OLLAMA_PROVIDER.configured_model,
            })
            return
        if route == "/api/ai/providers":
            if not self._has_safe_read_permission("readAiProviders"):
                self._send_json(403, {"error": "Permission denied to read AI provider status."})
                return
            self._send_json(200, {
                "preferredProvider": select_language_provider(
                    None,
                    _OPENAI_PROVIDER.configured,
                    os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA"),
                ),
                "openaiConfigured": _OPENAI_PROVIDER.configured,
                "ollamaConnected": _OLLAMA_PROVIDER.check_connection(),
                "imageGenerationConfigured": (
                    _OPENAI_PROVIDER.configured
                    and os.environ.get("IMAGE_GENERATION_PROVIDER", "").strip().lower() == "openai"
                ),
                "imageGenerationProvider": (
                    "OpenAI Images API"
                    if os.environ.get("IMAGE_GENERATION_PROVIDER", "").strip().lower() == "openai"
                    else "Unavailable"
                ),
            })
            return
        if route == "/api/ai/models":
            if not self._has_safe_read_permission("readAiModels"):
                self._send_json(403, {"error": "Permission denied to read available AI models."})
                return
            try:
                self._send_json(200, {
                    "models": _OLLAMA_PROVIDER.list_models(),
                    "configuredModel": _OLLAMA_PROVIDER.configured_model,
                })
            except AIProviderError as error:
                self._send_json(502, {"error": str(error)})
            return
        self._send_json(404, {"error": "Unknown Python backend route."})

    def do_POST(self) -> None:
        if not self._check_origin():
            return
        route = urlsplit(self.path).path
        if route == "/api/gesture/action":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                action_name = parsed.get("action") if isinstance(parsed, dict) else None
                plan = _GESTURE_ACTION_PLANS.get(action_name) if isinstance(action_name, str) else None
                if plan is None:
                    self._send_json(400, {"error": "Unsupported gesture action."})
                    return
                approved = isinstance(parsed, dict) and parsed.get("approved") is True
                if not authorize_computer_action_plan(plan, approved, _PERMISSION_ENGINE):
                    if any(
                        required_permission(
                            str(action.get("type", "")),
                            action.get("key") if isinstance(action.get("key"), str) else None,
                        ) == PermissionLevel.APPROVAL_REQUIRED
                        for action in plan["actions"]
                    ) and not approved:
                        self._send_json(409, {
                            "type": "ACTION_APPROVAL_REQUIRED",
                            "action": action_name,
                            "message": "Confirm this disruptive action in CLIRO before it runs.",
                        })
                    else:
                        self._send_json(403, {"error": "Gesture action permission denied."})
                    return
                self._send_json(200, execute_computer_action_plan(plan))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            return
        if route == "/api/projects/open":
            if not self._has_safe_read_permission("openUserProject"):
                self._send_json(403, {"error": "Permission denied to open this project."})
                return
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                project = open_project(parsed.get("path") if isinstance(parsed, dict) else None)
                self._send_json(200, open_registered_project(project["id"]))
            except ProjectWorkspaceError as error:
                self._send_json(error.status_code, {"error": str(error)})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            return
        project_action = re.fullmatch(r"/api/projects/([^/]+)/(open-folder|open-vscode)", route)
        if project_action:
            if not _PERMISSION_ENGINE.check_permission(ToolAction(
                name="openUserProjectLocation",
                level=PermissionLevel.LOW_RISK,
                description="Open a registered project folder after an explicit user click.",
            )):
                self._send_json(403, {"error": "Permission denied to open this project location."})
                return
            try:
                project = get_project(project_action.group(1))
                project_path = Path(project["path"]).resolve(strict=True)
                workspace_root = get_projects_root().resolve()
                if workspace_root not in project_path.parents or not project_path.is_dir():
                    self._send_json(403, {"error": "Project location is outside the configured CLIRO workspace."})
                    return
                if project_action.group(2) == "open-vscode":
                    result = open_project_in_vscode(str(project_path))
                else:
                    plan = {"actions": [{"type": "OPEN_FOLDER", "folder": str(project_path)}]}
                    if not authorize_computer_action_plan(plan, False, _PERMISSION_ENGINE):
                        self._send_json(403, {"error": "Permission denied to open the project folder."})
                        return
                    result = execute_computer_action_plan(plan)
                if result.get("verified") is not True:
                    self._send_json(502, {"error": result.get("message", "The project location could not be opened.")})
                else:
                    self._send_json(200, {"verified": True, "message": result["message"]})
            except (OSError, KeyError, TypeError, ProjectWorkspaceError) as error:
                status_code = error.status_code if isinstance(error, ProjectWorkspaceError) else 400
                self._send_json(status_code, {"error": str(error)})
            return
        if route == "/api/projects/create":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if (
                    not isinstance(parsed, dict)
                    or not _PERMISSION_ENGINE.check_permission(ToolAction(
                        name="createUserProject",
                        level=PermissionLevel.APPROVAL_REQUIRED,
                        description="Create a project after explicit user approval.",
                        approval_granted=parsed.get("confirmed") is True,
                    ))
                ):
                    self._send_json(403, {"error": "Project creation requires an explicit confirmation."})
                    return
                if parsed.get("generateWithAi") is not True:
                    self._send_json(400, {"error": "AI project generation is required; no starter files were written."})
                    return
                name = parsed.get("name")
                folder_name = parsed.get("folderName", name)
                description = parsed.get("description")
                language = parsed.get("language", parsed.get("template", "python"))
                if not all(isinstance(value, str) for value in (name, folder_name, description, language)):
                    self._send_json(400, {"error": "Project name, folder name, description, and language must be strings."})
                    return

                streaming = parse_qs(urlsplit(self.path).query).get("stream") == ["true"]
                if streaming:
                    self._start_event_stream()

                def report_progress(event: dict[str, Any]) -> None:
                    if streaming:
                        self._write_chat_event({"progress": event})

                generated = generate_and_create_project(
                    _OLLAMA_PROVIDER,
                    name.strip(),
                    folder_name.strip(),
                    description.strip(),
                    language.strip(),
                    progress=report_progress,
                )
                snapshot = generated["snapshot"]
                snapshot["activityEvents"] = []
                snapshot["generationNotice"] = ""
                snapshot["generation"] = generated["generation"]
                if streaming:
                    self._write_chat_event({"result": snapshot})
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    self.close_connection = True
                else:
                    self._send_json(201, snapshot)
            except ProjectGenerationError as error:
                if locals().get("streaming", False):
                    self._write_chat_event({"error": str(error)})
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    self.close_connection = True
                else:
                    self._send_json(502, {"error": str(error)})
            except ProjectWorkspaceError as error:
                if locals().get("streaming", False):
                    self._write_chat_event({"error": str(error)})
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    self.close_connection = True
                else:
                    self._send_json(error.status_code, {"error": str(error)})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            return
        if route.endswith("/analyze-file") and route.startswith("/api/projects/"):
            if not self._has_safe_read_permission("analyzeUserProjectFile"):
                self._send_json(403, {"error": "Permission denied to analyze this project file."})
                return
            project_id = route.split("/")[3]
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                file_path = parsed.get("path") if isinstance(parsed, dict) else None
                self._send_json(200, {"analysis": analyze_project_file(project_id, file_path)})
            except ProjectWorkspaceError as error:
                self._send_json(error.status_code, {"error": str(error)})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            return
        if route.endswith("/ask") and route.startswith("/api/projects/"):
            if not self._has_safe_read_permission("askAboutUserProject"):
                self._send_json(403, {"error": "Permission denied to read project context."})
                return
            project_id = route.split("/")[3]
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    self._send_json(400, {"error": "Invalid JSON request body."})
                    return
                project, context = assistant_context(project_id, parsed.get("question"))
                provider_name = select_language_provider(
                    parsed.get("provider"),
                    _OPENAI_PROVIDER.configured,
                    os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA"),
                )
                if provider_name == "OPENAI":
                    answer = _OPENAI_PROVIDER.chat(context)
                else:
                    model = parsed.get("model")
                    answer = _OLLAMA_PROVIDER.chat(
                        context,
                        model if isinstance(model, str) and model.strip() else None,
                    )
                self._send_json(200, {
                    "project": {"id": project["id"], "name": project["name"]},
                    "answer": answer,
                    "provider": provider_name,
                })
            except ProjectWorkspaceError as error:
                self._send_json(error.status_code, {"error": str(error)})
            except AIProviderError as error:
                self._send_json(502, {"error": str(error)})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            return
        if route.endswith("/analyze") and route.startswith("/api/projects/"):
            if not self._has_safe_read_permission("analyzeUserProject"):
                self._send_json(403, {"error": "Permission denied to analyze this project."})
                return
            project_id = route.split("/")[3]
            try:
                self._send_json(200, {"analysis": analyze_project(project_id)})
            except ProjectWorkspaceError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/ai/chat":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            streaming = parse_qs(urlsplit(self.path).query).get("stream") == ["true"]
            if streaming:
                self._start_event_stream()
                self._write_chat_event({"activity": {
                    "stage": "REQUEST_RECEIVED",
                    "status": "RUNNING",
                    "message": "Request received. Waiting for the assistant response.",
                    "at": datetime.now().astimezone().isoformat(),
                }})
            result = self._local_datetime_result(body or b"")
            if result is not None:
                if streaming:
                    self._send_event_stream(result, start=False)
                else:
                    self._send_json(200, result)
                return
            try:
                chat_result = self._python_chat_result(
                    body or b"",
                    on_chunk=self._send_streamed_chat_chunk if streaming else None,
                )
            except ChatRequestError as error:
                if streaming:
                    self._send_chat_error_stream(str(error), start=False)
                else:
                    self._send_json(400, {"error": str(error)})
                return
            except AIProviderError as error:
                if streaming:
                    self._send_chat_error_stream(str(error), start=False)
                else:
                    self._send_json(502, {"error": str(error)})
                return
            if chat_result is not None:
                if streaming:
                    self._send_chat_event_stream(chat_result, start=False)
                else:
                    self._send_json(200, chat_result)
                return
            if streaming:
                self._send_chat_error_stream(
                    "This route is not implemented by the Python backend.",
                    start=False,
                )
            else:
                self._send_json(404, {"error": "This route is not implemented by the Python backend."})
            return
        self._send_json(404, {"error": "Unknown Python backend route."})

    def do_PUT(self) -> None:
        self._send_json(404, {"error": "Unknown Python backend route."})

    def do_PATCH(self) -> None:
        self._send_json(404, {"error": "Unknown Python backend route."})

    def do_DELETE(self) -> None:
        self._send_json(404, {"error": "Unknown Python backend route."})

    def _local_datetime_result(self, body_bytes: bytes) -> dict[str, str] | None:
        try:
            if not body_bytes or len(body_bytes) > 1024 * 1024:
                return None
            body = json.loads(body_bytes)
        except (ValueError, json.JSONDecodeError):
            return None

        if not isinstance(body, dict) or not isinstance(body.get("prompt"), str):
            return None
        answer = answer_local_datetime(body["prompt"])
        if answer is None:
            return None
        if not self._has_safe_read_permission("answerLocalDateTime"):
            return {
                "type": "CLIRO_RESPONSE",
                "answer": "Permission denied to read the computer's local date and time.",
                "provider": "PYTHON_POLICY",
            }
        return {
            "type": "AI_RESPONSE",
            "answer": answer,
            "response": answer,
            "provider": "PYTHON_LOCAL_TIME",
        }

    def _python_chat_result(
        self,
        body_bytes: bytes,
        on_chunk: Callable[[str], None] | None = None,
    ) -> dict[str, object] | None:
        try:
            body = json.loads(body_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(body, dict) or not isinstance(body.get("prompt"), str):
            return None

        prompt = body["prompt"].strip()
        if not prompt:
            return None

        if is_system_info_query(prompt):
            if not self._has_safe_read_permission("readSystemStatus"):
                return {
                    "type": "CLIRO_RESPONSE",
                    "answer": "Permission denied to read this computer's system information.",
                    "provider": "PYTHON_POLICY",
                }
            answer = get_system_info_answer()
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_SYSTEM_INFO",
            }

        if is_process_query(prompt):
            if not self._has_safe_read_permission("readSystemStatus"):
                return {
                    "type": "CLIRO_RESPONSE",
                    "answer": "Permission denied to inspect running processes.",
                    "provider": "PYTHON_POLICY",
                }
            answer = get_running_processes_answer()
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_SYSTEM_INFO",
            }

        if is_network_query(prompt):
            if not self._has_safe_read_permission("readSystemStatus"):
                return {
                    "type": "CLIRO_RESPONSE",
                    "answer": "Permission denied to inspect local network interfaces.",
                    "provider": "PYTHON_POLICY",
                }
            answer = get_network_status_answer()
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_SYSTEM_INFO",
            }

        plan = plan_computer_action(prompt)
        if plan is not None:
            if "unsupported" in plan:
                if plan.get("action_type") == "ACTION_UNAVAILABLE":
                    message = plan["unsupported"]
                    action = {
                        "type": "ACTION_UNAVAILABLE",
                        "verified": False,
                        "message": message,
                    }
                    return {
                        "type": "ACTION_RESULT",
                        "action": action,
                        "answer": message,
                        "response": message,
                        "provider": "PYTHON_POLICY",
                    }
                return {
                    "type": "CLIRO_RESPONSE",
                    "answer": plan["unsupported"],
                    "provider": "PYTHON_POLICY",
                }
            actions = plan.get("actions")
            approval_granted = body.get("approvalGranted") is True
            if not authorize_computer_action_plan(plan, approval_granted, _PERMISSION_ENGINE):
                requires_approval = any(
                    isinstance(action, dict)
                    and _computer_action_requires_approval(action)
                    for action in actions or []
                )
                return {
                    "type": "CLIRO_RESPONSE",
                    "answer": (
                        "This action requires explicit approval in CLIRO before it can run. "
                        "No computer action was taken."
                        if requires_approval
                        else "Permission denied. No computer action was taken."
                    ),
                    "provider": "PYTHON_POLICY",
                }
            action_result = execute_computer_action_plan(plan)
            return {
                "type": "ACTION_RESULT",
                "action": action_result,
                "answer": action_result["message"],
                "response": action_result["message"],
                "provider": "PYTHON_COMPUTER_ACTION",
            }

        project_req = _parse_project_creation_request(prompt)
        if project_req is not None:
            approval_decision = body.get("approvalGranted")
            approval_request_id = body.get("approvalRequestId")
            if approval_decision is False and isinstance(approval_request_id, str):
                _PENDING_PROJECT_APPROVALS.pop(approval_request_id, None)
                return {
                    "type": "ACTION_RESULT",
                    "action": {
                        "type": "ACTION_CANCELLED",
                        "message": "Project creation cancelled. No files or folders were created.",
                    },
                    "provider": "PYTHON_PROJECT_PLANNER",
                }
            if approval_decision is not True:
                try:
                    ai_plan = create_project_plan(
                        _OLLAMA_PROVIDER,
                        project_req["name"],
                        project_req["description"],
                        project_req["template"],
                    )
                except ProjectGenerationError as error:
                    return {
                        "type": "ACTION_RESULT",
                        "action": {
                            "type": "ACTION_FAILED",
                            "verified": False,
                            "message": f"Ollama could not prepare the project plan: {error}",
                        },
                        "provider": "PYTHON_PROJECT_PLANNER",
                    }
                request_id = str(uuid4())
                expires_at = (datetime.now().astimezone() + timedelta(minutes=10)).isoformat()
                project_req["plan"] = ai_plan
                _PENDING_PROJECT_APPROVALS[request_id] = project_req
                return {
                    "type": "ACTION_RESULT",
                    "action": {
                        "type": "ACTION_APPROVAL_REQUIRED",
                        "approvalRequestId": request_id,
                        "projectName": project_req["name"],
                        "projectTemplate": project_req["template"],
                        "expiresAt": expires_at,
                        "projectPlan": {
                            "projectName": project_req["name"],
                            "description": ai_plan["summary"] or project_req["description"],
                            "language": project_req["template"].capitalize(),
                            "frontend": "HTML/CSS/JavaScript" if project_req["template"] in ("html", "react") else "None",
                            "backend": "Python" if project_req["template"] == "python" else (
                                "Java" if project_req["template"] == "java" else "Node.js"
                            ),
                            "database": "As described in the project plan",
                            "features": ai_plan["architecture"],
                            "roles": [],
                            "folders": ai_plan["directories"],
                            "files": [entry["path"] for entry in ai_plan["files"]],
                            "dependencies": ai_plan["dependencies"],
                            "commands": ai_plan["runInstructions"],
                            "testPlan": ["Validate generated files and Python syntax where applicable"],
                        },
                    },
                    "provider": "PYTHON_PROJECT_PLANNER",
                }

            pending = _PENDING_PROJECT_APPROVALS.pop(str(approval_request_id), None) if approval_request_id else None
            resolved_req = pending or project_req
            try:
                generated = generate_and_create_project(
                    _OLLAMA_PROVIDER,
                    resolved_req["name"],
                    resolved_req["name"],
                    resolved_req["description"],
                    resolved_req["template"],
                    project_plan=resolved_req.get("plan"),
                )
                created = generated["project"]
                snapshot = generated["snapshot"]
                file_names = [f["path"] for f in snapshot.get("files", [])]
                return {
                    "type": "PROJECT_CREATED",
                    "projectResult": {
                        "type": "PROJECT_CREATED",
                        "verified": True,
                        "projectId": created["id"],
                        "path": created["path"],
                        "files": file_names,
                        "generation": generated["generation"],
                        "message": (
                            f"Created project '{created['name']}' at {created['path']} "
                            f"with {len(file_names)} verified populated file(s): {', '.join(file_names[:12])}."
                        ),
                    },
                    "provider": "PYTHON_PROJECT_WORKSPACE",
                }
            except (ProjectGenerationError, ProjectWorkspaceError) as error:
                return {
                    "type": "PROJECT_CREATED",
                    "projectResult": {
                        "type": "PROJECT_CREATE_FAILED",
                        "verified": False,
                        "message": str(error),
                    },
                    "provider": "PYTHON_PROJECT_WORKSPACE",
                }

        if is_current_fact_query(prompt) and is_tamil_nadu_cm_query(prompt):
            return _current_tamil_nadu_cm_result()

        if is_current_fact_query(prompt) or is_openai_founder_query(prompt):
            return {
                "type": "CLIRO_RESPONSE",
                "answer": (
                    "I can't verify that current or time-sensitive fact from an attributed source "
                    "in this backend build, so I won't guess."
                ),
                "provider": "PYTHON_POLICY",
            }

        if should_use_legacy_route(prompt):
            return {
                "type": "CLIRO_RESPONSE",
                "answer": (
                    "That project or computer-control feature is not available in this Python "
                    "backend build. No project or computer changes were made."
                ),
                "provider": "PYTHON_POLICY",
            }

        if not self._has_safe_read_permission("chatWithLanguageModel"):
            return {
                "type": "CLIRO_RESPONSE",
                "answer": "Permission denied to submit this conversation to the configured AI provider.",
                "provider": "PYTHON_POLICY",
            }

        try:
            history = normalize_conversation_history(body.get("history"))
        except ValueError as error:
            raise ChatRequestError(str(error)) from error

        provider_name = select_language_provider(
            body.get("provider"),
            _OPENAI_PROVIDER.configured,
            os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA"),
        )
        if provider_name == "OPENAI":
            answer = _OPENAI_PROVIDER.chat(prompt, history)
        else:
            model = body.get("model")
            if on_chunk is not None:
                answer = _OLLAMA_PROVIDER.chat(
                    prompt,
                    model if isinstance(model, str) and model.strip() else None,
                    history,
                    on_chunk=on_chunk,
                )
            else:
                answer = _OLLAMA_PROVIDER.chat(
                    prompt,
                    model if isinstance(model, str) and model.strip() else None,
                    history,
                )
        return {
            "type": "AI_RESPONSE",
            "answer": answer,
            "response": answer,
            "provider": provider_name,
        }

    def _send_chat_event_stream(self, result: dict[str, object], start: bool = True) -> None:
        provider = result.get("provider", "PYTHON")
        request_id = str(uuid4())
        timestamp = datetime.now().astimezone().isoformat()
        if start:
            self._start_event_stream()
        stages = [
            ("REQUEST_RECEIVED", "Request received by CLIRO."),
            ("QUERY_CLASSIFICATION", "Chat request routed through the Python backend."),
            ("PROVIDER_SELECTION", f"{provider} selected by backend configuration."),
        ]
        if provider in ("OLLAMA", "OPENAI"):
            stages.append((
                "OLLAMA_REQUEST" if provider == "OLLAMA" else "OPENAI_REQUEST",
                f"{provider} returned a response.",
            ))
        stages.extend([
            ("RESPONSE_PROCESSING", "Response processing completed."),
            ("RESPONSE_READY", "Response ready."),
        ])
        for stage, message in stages:
            self._write_chat_event({
                "activity": {
                    "stage": stage,
                    "status": "COMPLETED",
                    "message": message,
                    "at": timestamp,
                    "timestamp": timestamp,
                    "requestId": request_id,
                    "actionId": request_id,
                }
            })
        self._write_chat_event({"provider": provider})
        self._write_chat_event({"result": result})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True

    def _send_chat_error_stream(self, message: str, start: bool = True) -> None:
        if start:
            self._start_event_stream()
        request_id = str(uuid4())
        timestamp = datetime.now().astimezone().isoformat()
        self._write_chat_event({"activity": {
            "stage": "FAILED",
            "status": "FAILED",
            "message": message,
            "at": timestamp,
            "timestamp": timestamp,
            "requestId": request_id,
            "actionId": request_id,
        }})
        self._write_chat_event({"error": message})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True

    def _start_event_stream(self) -> None:
        origin = self.headers.get("Origin")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self._add_cors_headers(origin)
        self.end_headers()

    def _write_chat_event(self, event: dict[str, object]) -> None:
        encoded = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.wfile.write(b"data: " + encoded + b"\n\n")
        self.wfile.flush()

    def _send_streamed_chat_chunk(self, chunk: str) -> None:
        self._write_chat_event({"chunk": chunk})

    def _has_safe_read_permission(self, action_name: str) -> bool:
        return _PERMISSION_ENGINE.check_permission(ToolAction(
            name=action_name,
            level=PermissionLevel.SAFE_READ,
            description="Read-only Python backend request",
        ))


    def _send_event_stream(self, result: dict[str, str], start: bool = True) -> None:
        if start:
            self._start_event_stream()
        request_id = str(uuid4())
        timestamp = datetime.now().astimezone().isoformat()

        for stage, message in (
            ("REQUEST_RECEIVED", "Request received by CLIRO."),
            ("QUERY_CLASSIFICATION", "Local date/time request."),
            ("RESPONSE_READY", "Response ready from the computer's local clock."),
        ):
            self._write_chat_event({
                "activity": {
                    "stage": stage,
                    "status": "COMPLETED",
                    "message": message,
                    "at": timestamp,
                    "timestamp": timestamp,
                    "requestId": request_id,
                    "actionId": request_id,
                }
            })
        self._write_chat_event({"provider": "PYTHON_LOCAL_TIME"})
        self._write_chat_event({"result": result})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()
        self.close_connection = True

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        origin = self.headers.get("Origin")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._add_cors_headers(origin)
        self.end_headers()
        self.wfile.write(body)

    def _add_cors_headers(self, origin: str | None) -> None:
        if origin and _ALLOWED_ORIGIN.fullmatch(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _check_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin or _ALLOWED_ORIGIN.fullmatch(origin):
            return True
        self.close_connection = True
        self._send_json(403, {"error": "CORS origin is not allowed."})
        return False

    def _read_request_body(self) -> bytes | None:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return None
        try:
            length = int(length_header)
        except ValueError:
            self._request_rejected = True
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return None
        if length < 0 or length > 16 * 1024 * 1024:
            self._request_rejected = True
            self._send_json(413, {"error": "Request body exceeds the 16 MB limit."})
            return None
        return self.rfile.read(length)

    def log_message(self, format_string: str, *args: object) -> None:
        print(f"[CLIRO Python API] {self.address_string()} - {format_string % args}")


def _computer_action_requires_approval(action: dict[str, object]) -> bool:
    level = required_permission(
        str(action.get("type", "")),
        action.get("key") if isinstance(action.get("key"), str) else None,
    )
    return level == PermissionLevel.APPROVAL_REQUIRED


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), CliroHandler)
    print(f"CLIRO Python API running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
