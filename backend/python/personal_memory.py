from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from uuid import uuid4
from datetime import datetime, timezone


CATEGORIES = {"user_preference", "project_context", "general_context"}
MAX_TITLE_CHARS = 80
MAX_CONTENT_CHARS = 2000
MAX_MEMORIES = 500
MAX_RETRIEVED_MEMORIES = 8
MAX_RETRIEVED_CHARS = 4000

_SENSITIVE_PATTERNS = (
    re.compile(r"\b(?:password|passwd|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|private[_ -]?key|credit[_ -]?card|cvv|bank[_ -]?account|insurance[_ -]?id)\b", re.I),
    re.compile(r"\b(?:medical|diagnosis|health[_ -]?record|prescription|ssn|social[_ -]?security)\b", re.I),
    re.compile(r"\b(?:bank[_ -]?balance|salary|income|iban|debit[_ -]?card|passport[_ -]?number)\b", re.I),
)


class MemoryError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def memory_file_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "CLIRO" / "memory.json"
    return Path.home() / ".local" / "share" / "cliro" / "memory.json"


def _empty_document() -> dict[str, Any]:
    return {
        "version": 1,
        "enabled": False,
        "cloudSharing": False,
        "memories": [],
        "updatedAt": _now(),
    }


def contains_sensitive_information(value: str) -> bool:
    return any(pattern.search(value) for pattern in _SENSITIVE_PATTERNS)


class PersonalMemoryStore:
    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or memory_file_path()
        self.warning = ""

    def _load(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return _empty_document()
        try:
            document = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            self.warning = "Saved memory data was corrupted and could not be read. No recovered memory was assumed."
            return _empty_document()
        if not isinstance(document, dict):
            self.warning = "Saved memory data had an invalid format and was ignored."
            return _empty_document()
        memories = document.get("memories")
        if not isinstance(memories, list):
            self.warning = "Saved memory records had an invalid format and were ignored."
            document["memories"] = []
        valid: list[dict[str, Any]] = []
        for memory in memories if isinstance(memories, list) else []:
            try:
                valid.append(validate_memory_record(memory, existing=True))
            except MemoryError:
                continue
        document["memories"] = valid
        document["enabled"] = document.get("enabled") is True
        document["cloudSharing"] = document.get("cloudSharing") is True
        document["version"] = 1
        return document

    def _save(self, document: dict[str, Any]) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        document["updatedAt"] = _now()
        temporary = self.file_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(document, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, self.file_path)

    def status(self) -> dict[str, Any]:
        document = self._load()
        result = {
            "enabled": document["enabled"],
            "cloudSharing": document["cloudSharing"],
            "count": len(document["memories"]),
        }
        if self.warning:
            result["warning"] = self.warning
            self.warning = ""
        return result

    def set_status(self, enabled: bool | None = None, cloud_sharing: bool | None = None) -> dict[str, Any]:
        document = self._load()
        if enabled is not None:
            document["enabled"] = enabled
            if not enabled:
                document["cloudSharing"] = False
        if cloud_sharing is not None:
            if cloud_sharing and document["enabled"] is not True:
                raise MemoryError("Memory must be enabled before cloud sharing can be enabled.")
            document["cloudSharing"] = cloud_sharing
        self._save(document)
        return self.status()

    def list_memories(self) -> list[dict[str, Any]]:
        document = self._load()
        if document["enabled"] is not True:
            return []
        memories = document["memories"]
        return sorted(memories, key=lambda item: item["updatedAt"], reverse=True)

    def save_memory(self, category: str, title: str, content: str) -> dict[str, Any]:
        document = self._load()
        if document["enabled"] is not True:
            raise MemoryError("Personal memory is disabled.", 409)
        if len(document["memories"]) >= MAX_MEMORIES:
            raise MemoryError("Personal memory capacity is full.", 409)
        record = validate_memory_record({
            "id": str(uuid4()),
            "category": category,
            "title": title,
            "content": content,
            "createdAt": _now(),
            "updatedAt": _now(),
        })
        document["memories"].append(record)
        self._save(document)
        return record

    def update_memory(self, memory_id: str, category: str | None, title: str | None, content: str | None) -> dict[str, Any]:
        document = self._load()
        if document["enabled"] is not True:
            raise MemoryError("Personal memory is disabled.", 409)
        for index, existing in enumerate(document["memories"]):
            if existing["id"] != memory_id:
                continue
            updated = {
                **existing,
                "category": category if category is not None else existing["category"],
                "title": title if title is not None else existing["title"],
                "content": content if content is not None else existing["content"],
                "updatedAt": _now(),
            }
            updated = validate_memory_record(updated, existing=True)
            document["memories"][index] = updated
            self._save(document)
            return updated
        raise MemoryError("Memory record not found.", 404)

    def delete_memory(self, memory_id: str) -> bool:
        document = self._load()
        if document["enabled"] is not True:
            raise MemoryError("Personal memory is disabled.", 409)
        remaining = [item for item in document["memories"] if item["id"] != memory_id]
        if len(remaining) == len(document["memories"]):
            raise MemoryError("Memory record not found.", 404)
        document["memories"] = remaining
        self._save(document)
        return True

    def clear(self) -> int:
        document = self._load()
        count = len(document["memories"])
        document["memories"] = []
        document["cloudSharing"] = False
        self._save(document)
        return count


def validate_memory_record(value: object, existing: bool = False) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise MemoryError("Memory record must be a JSON object.")
    category = value.get("category")
    title = value.get("title")
    content = value.get("content")
    memory_id = value.get("id")
    if category not in CATEGORIES:
        raise MemoryError("Memory category is invalid.")
    if not isinstance(title, str) or not title.strip():
        raise MemoryError("Memory title is required.")
    if len(title.strip()) > MAX_TITLE_CHARS:
        raise MemoryError(f"Memory title cannot exceed {MAX_TITLE_CHARS} characters.")
    if not isinstance(content, str) or not content.strip():
        raise MemoryError("Memory content is required.")
    if len(content.strip()) > MAX_CONTENT_CHARS:
        raise MemoryError(f"Memory content cannot exceed {MAX_CONTENT_CHARS} characters.")
    if contains_sensitive_information(title + "\n" + content):
        raise MemoryError("Sensitive information cannot be saved as personal memory.")
    if existing:
        if not isinstance(memory_id, str) or not memory_id:
            raise MemoryError("Memory record ID is invalid.")
        if not isinstance(value.get("createdAt"), str) or not isinstance(value.get("updatedAt"), str):
            raise MemoryError("Memory record timestamps are invalid.")
    else:
        memory_id = memory_id if isinstance(memory_id, str) and memory_id else str(uuid4())
    return {
        "id": memory_id,
        "category": category,
        "title": title.strip(),
        "content": content.strip(),
        "createdAt": value.get("createdAt") if existing else _now(),
        "updatedAt": value.get("updatedAt") if existing else _now(),
    }


def retrieve_memory_context(
    store: PersonalMemoryStore,
    prompt: str,
    provider_name: str,
) -> str:
    status = store.status()
    if not status["enabled"]:
        return ""
    if provider_name == "OPENAI" and not status["cloudSharing"]:
        return ""

    prompt_lower = prompt.casefold()
    memories = store.list_memories()
    scored: list[tuple[int, dict[str, Any]]] = []
    prompt_words = {word for word in re.findall(r"[a-z0-9]+", prompt_lower) if len(word) >= 3}
    for memory in memories:
        text = f"{memory['title']} {memory['content']} {memory['category']}".casefold()
        words = set(re.findall(r"[a-z0-9]+", text))
        score = len(prompt_words & words)
        if memory["category"] == "project_context" and re.search(r"\b(?:project|workspace|code|build|app)\b", prompt_lower):
            score += 3
        if memory["category"] == "general_context" and re.search(r"\b(?:remember|prefer|context|ongoing|work)\b", prompt_lower):
            score += 2
        if score > 0:
            scored.append((score, memory))
    scored.sort(key=lambda item: (item[0], item[1]["updatedAt"]), reverse=True)

    lines: list[str] = []
    chars = 0
    for _score, memory in scored[:MAX_RETRIEVED_MEMORIES]:
        line = f"- [{memory['category']}] {memory['title']}: {memory['content']}"
        if chars + len(line) > MAX_RETRIEVED_CHARS:
            break
        lines.append(line)
        chars += len(line)
    if not lines:
        return ""
    return (
        "Approved personal memory context (use only if relevant, never repeat secrets or imply unapproved facts):\n"
        + "\n".join(lines)
    )
