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
from email.parser import BytesParser
from email.policy import default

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
from personal_memory import (
    MemoryError,
    PersonalMemoryStore,
    retrieve_memory_context,
)
from personal_manager import (
    PersonalManagerError,
    PersonalManagerStore,
)
from document_intelligence import (
    DocumentError,
    DocumentIntelligenceStore,
)
from hybrid_intelligence import (
    AIUsageTracker,
    HybridContextManager,
    HybridIntelligenceSettings,
    TASK_CATEGORIES,
    classify_task,
    select_ollama_model,
    select_provider,
    start_timer,
)
from smart_pc import (
    SmartPCError,
    SmartPCStore,
    execute_workflow,
    get_applications,
    get_largest_folders,
    get_system_overview,
    open_approved_file,
    reveal_approved_file,
    get_approved_roots,
    search_files,
    search_folders,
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
_PERSONAL_MEMORY_STORE = PersonalMemoryStore()
_PERSONAL_MANAGER_STORE = PersonalManagerStore()
_DOCUMENT_STORE = DocumentIntelligenceStore()
_SMART_PC_STORE = SmartPCStore()
_HYBRID_SETTINGS = HybridIntelligenceSettings()
_AI_USAGE = AIUsageTracker()
_HYBRID_CONTEXT = HybridContextManager()
_GESTURE_ACTION_PLANS = {
    "OPEN_ANTIGRAVITY": {"actions": [{"type": "OPEN_APPLICATION", "application": "Antigravity"}]},
    "VOLUME_UP": {"actions": [{"type": "PRESS_KEY", "key": "VOLUME_UP"}]},
    "VOLUME_DOWN": {"actions": [{"type": "PRESS_KEY", "key": "VOLUME_DOWN"}]},
    "MINIMIZE_WINDOWS": {"actions": [{"type": "MINIMIZE_ALL_WINDOWS"}]},
    "LOCK_SCREEN": {"actions": [{"type": "LOCK_WORKSTATION"}]},
}


def _tracked_provider_call(provider_name: str, action: Callable[[], str]) -> str:
    started = start_timer()
    try:
        answer = action()
    except AIProviderError:
        _AI_USAGE.record(provider_name, (start_timer() - started) * 1000, failed=True)
        raise
    _AI_USAGE.record(provider_name, (start_timer() - started) * 1000)
    return answer


def _safe_manager_date(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=datetime.now().astimezone().tzinfo)
        return parsed
    except ValueError:
        return datetime.min.replace(tzinfo=datetime.now().astimezone().tzinfo)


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
    if re.search(r"^(?:please\s+)?(?:create|add|make)\s+(?:a\s+)?(?:task|reminder)\b", normalized, re.I):
        return None
    if re.search(r"^(?:please\s+)?(?:remind me|create|add|make)\b.*\bstudy session\b", normalized, re.I):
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
        if route == "/api/ai/intelligence":
            if not self._has_safe_read_permission("readAiProviders"):
                self._send_json(403, {"error": "Permission denied to read AI intelligence settings."})
                return
            settings = _HYBRID_SETTINGS.status(os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper())
            try:
                ollama_models = _OLLAMA_PROVIDER.list_models()
                ollama_error = ""
                ollama_connected = True
                ollama_models_discovered = True
            except AIProviderError as error:
                ollama_models = []
                ollama_error = str(error)
                ollama_connected = False
                ollama_models_discovered = False
            openai_models: list[str] = []
            openai_error = ""
            if _OPENAI_PROVIDER.configured:
                try:
                    openai_models = _OPENAI_PROVIDER.list_models()
                    openai_connected = True
                except AIProviderError as error:
                    openai_error = str(error)
                    openai_connected = False
            else:
                openai_connected = False
            selection_warnings: list[str] = []
            saved_ollama_model = settings.get("selectedOllamaModel")
            ollama_selected_model = saved_ollama_model or _OLLAMA_PROVIDER.configured_model
            if saved_ollama_model and ollama_models_discovered and saved_ollama_model not in ollama_models:
                selection_warnings.append(
                    f"Saved Ollama model '{saved_ollama_model}' is unavailable; choose an installed model."
                )
                ollama_selected_model = select_ollama_model(
                    "general_conversation",
                    None,
                    ollama_models,
                    _OLLAMA_PROVIDER.configured_model,
                )
            saved_openai_model = settings.get("selectedOpenAIModel")
            openai_selected_model = saved_openai_model or (
                _OPENAI_PROVIDER.configured_model if _OPENAI_PROVIDER.configured else ""
            )
            if saved_openai_model and openai_connected and saved_openai_model not in openai_models:
                selection_warnings.append(
                    f"Saved OpenAI model '{saved_openai_model}' is unavailable; choose an available model."
                )
                openai_selected_model = _OPENAI_PROVIDER.configured_model if _OPENAI_PROVIDER.configured_model in openai_models else (
                    openai_models[0] if openai_models else ""
                )
            self._send_json(200, {
                **settings,
                "taskCategories": sorted(TASK_CATEGORIES),
                "selectionWarning": " ".join(selection_warnings),
                "ollama": {
                    "connected": ollama_connected,
                    "configuredModel": _OLLAMA_PROVIDER.configured_model,
                    "selectedModel": ollama_selected_model,
                    "models": ollama_models,
                    "error": ollama_error,
                },
                "openai": {
                    "configured": _OPENAI_PROVIDER.configured,
                    "connected": openai_connected,
                    "configuredModel": _OPENAI_PROVIDER.configured_model if _OPENAI_PROVIDER.configured else "",
                    "selectedModel": openai_selected_model,
                    "models": openai_models,
                    "error": openai_error,
                },
            })
            return
        if route == "/api/ai/usage":
            if not self._has_safe_read_permission("readAiProviders"):
                self._send_json(403, {"error": "Permission denied to read AI usage."})
                return
            self._send_json(200, _AI_USAGE.snapshot())
            return
        if route == "/api/memory/status":
            self._send_json(200, _PERSONAL_MEMORY_STORE.status())
            return
        if route == "/api/memory":
            self._send_json(200, {"memories": _PERSONAL_MEMORY_STORE.list_memories()})
            return
        if route == "/api/manager/status":
            self._send_json(200, _PERSONAL_MANAGER_STORE.status())
            return
        if route == "/api/manager/tasks":
            query = parse_qs(urlsplit(self.path).query)
            try:
                tasks = _PERSONAL_MANAGER_STORE.list_tasks(
                    query.get("status", [None])[0],
                    query.get("priority", [None])[0],
                )
                self._send_json(200, {"tasks": tasks})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/manager/reminders":
            self._send_json(200, {"reminders": _PERSONAL_MANAGER_STORE.list_reminders()})
            return
        if route == "/api/manager/reminders/due":
            due = _PERSONAL_MANAGER_STORE.acknowledge_due_reminders()
            self._send_json(200, {"reminders": due, "newNotifications": len(due)})
            return
        if route == "/api/manager/study":
            self._send_json(200, {"studySessions": _PERSONAL_MANAGER_STORE.list_study_sessions()})
            return
        if route == "/api/manager/daily":
            now = datetime.now().astimezone()
            tasks = _PERSONAL_MANAGER_STORE.list_tasks()
            sessions = _PERSONAL_MANAGER_STORE.list_study_sessions()
            today = now.date().isoformat()
            pending = [task for task in tasks if task["status"] == "pending"]
            completed = [task for task in tasks if task["status"] == "completed"]
            today_tasks = [
                task for task in tasks
                if task.get("dueDate") and _safe_manager_date(task["dueDate"]).date().isoformat() == today
            ]
            overdue = [
                task for task in pending
                if task.get("dueDate") and _safe_manager_date(task["dueDate"]) < now
            ]
            today_sessions = [session for session in sessions if session["plannedDate"] == today]
            self._send_json(200, {
                "date": today,
                "timezone": now.tzname() or "Local",
                "todayTasks": today_tasks,
                "pendingTasks": pending,
                "completedTasks": completed,
                "overdueTasks": overdue,
                "todayStudySessions": today_sessions,
                "summary": _PERSONAL_MANAGER_STORE.status(),
            })
            return
        if route == "/api/documents/status":
            self._send_json(200, _DOCUMENT_STORE.status())
            return
        if route == "/api/documents":
            self._send_json(200, {"documents": _DOCUMENT_STORE.list_documents()})
            return
        if route == "/api/smart-pc/status":
            self._send_json(200, _SMART_PC_STORE.status())
            return
        if route == "/api/smart-pc/system":
            self._send_json(200, get_system_overview())
            return
        if route == "/api/smart-pc/storage":
            overview = get_system_overview()
            self._send_json(200, {"volumes": overview["volumes"], "summary": overview["memory"]})
            return
        if route == "/api/smart-pc/apps":
            self._send_json(200, {"applications": get_applications()})
            return
        if route == "/api/smart-pc/history":
            self._send_json(200, {"history": _SMART_PC_STORE.history()})
            return
        if route == "/api/smart-pc/search":
            query = parse_qs(urlsplit(self.path).query)
            kind = query.get("kind", ["files"])[0]
            try:
                if kind == "folders":
                    results = search_folders(
                        query.get("root", [None])[0],
                        query.get("name", [""])[0],
                    )
                else:
                    results = search_files(
                        query.get("root", [None])[0],
                        query.get("name", [""])[0],
                        query.get("extension", [""])[0],
                        query.get("modifiedAfter", [None])[0],
                    )
                self._send_json(200, {"results": results})
            except SmartPCError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/smart-pc/largest-folders":
            query = parse_qs(urlsplit(self.path).query)
            try:
                folders = get_largest_folders(query.get("root", [None])[0])
                self._send_json(200, {"folders": folders})
            except SmartPCError as error:
                self._send_json(error.status_code, {"error": str(error)})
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
            hybrid_settings = _HYBRID_SETTINGS.status(
                os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper()
            )
            self._send_json(200, {
                "preferredProvider": select_language_provider(
                    None,
                    _OPENAI_PROVIDER.configured,
                    hybrid_settings["preferredProvider"],
                ),
                "openaiConfigured": _OPENAI_PROVIDER.configured,
                "ollamaConnected": _OLLAMA_PROVIDER.check_connection(),
                "automaticRouting": hybrid_settings["automaticRouting"],
                "cloudFallback": hybrid_settings["cloudFallback"],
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
        if route == "/api/ai/intelligence":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise ValueError("AI settings must be a JSON object.")
                if (
                    "selectedOllamaModel" in parsed
                    and isinstance(parsed["selectedOllamaModel"], str)
                    and parsed["selectedOllamaModel"]
                ):
                    models = _OLLAMA_PROVIDER.list_models()
                    if parsed["selectedOllamaModel"] not in models:
                        raise ValueError("Select an installed Ollama model.")
                if (
                    "selectedOpenAIModel" in parsed
                    and isinstance(parsed["selectedOpenAIModel"], str)
                    and parsed["selectedOpenAIModel"]
                ):
                    if not _OPENAI_PROVIDER.configured:
                        raise ValueError("OpenAI is not configured.")
                    models = _OPENAI_PROVIDER.list_models()
                    if parsed["selectedOpenAIModel"] not in models:
                        raise ValueError("Select an available OpenAI model.")
                if (
                    parsed.get("cloudFallback") is True
                    or parsed.get("projectCloudSharing") is True
                ) and not _OPENAI_PROVIDER.configured:
                    raise ValueError("Configure OpenAI before enabling cloud features.")
                updated = _HYBRID_SETTINGS.update(
                    parsed,
                    os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper(),
                )
                self._send_json(200, updated)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except AIProviderError as error:
                self._send_json(502, {"error": str(error)})
            except ValueError as error:
                self._send_json(400, {"error": str(error)})
            return
        if route == "/api/smart-pc/file/open" or route == "/api/smart-pc/file/reveal":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise SmartPCError("File operation request must be a JSON object.")
                approved = parsed.get("approved") is True
                path = parsed.get("path")
                if route.endswith("/open"):
                    result = open_approved_file(path, approved)
                else:
                    result = reveal_approved_file(path, approved)
                _SMART_PC_STORE.log_action(
                    "OPEN_FILE" if route.endswith("/open") else "REVEAL_FILE",
                    str(path or ""),
                    "APPROVED" if approved else "DENIED",
                    "SUCCESS" if result["verified"] else "FAILED",
                    "" if result["verified"] else result["message"],
                )
                self._send_json(200 if result["verified"] else 403, result)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except (SmartPCError, OSError) as error:
                self._send_json(error.status_code if isinstance(error, SmartPCError) else 500, {"error": str(error)})
            return
        if route == "/api/smart-pc/app":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise SmartPCError("Application request must be a JSON object.")
                action_type = parsed.get("action")
                application = parsed.get("application")
                approved = parsed.get("approved") is True
                plan = {"actions": [{"type": action_type, "application": application}]}
                if not authorize_computer_action_plan(plan, approved, _PERMISSION_ENGINE):
                    result = {"verified": False, "type": "PERMISSION_DENIED", "message": "Application action permission denied."}
                else:
                    result = execute_computer_action_plan(plan)
                _SMART_PC_STORE.log_action(
                    str(action_type or "APPLICATION_ACTION"),
                    str(application or ""),
                    "APPROVED" if approved else "DENIED",
                    "SUCCESS" if result.get("verified") else "FAILED",
                    "" if result.get("verified") else result.get("message", ""),
                )
                self._send_json(200 if result.get("verified") else 403, result)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except SmartPCError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/smart-pc/workflow":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise SmartPCError("Workflow request must be a JSON object.")
                result = execute_workflow(
                    str(parsed.get("name", "")),
                    parsed.get("approved") is True,
                    _PERMISSION_ENGINE,
                    _SMART_PC_STORE,
                )
                status = 200 if result["verified"] or result["type"] == "WORKFLOW_APPROVAL_REQUIRED" else 422
                self._send_json(status, result)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except SmartPCError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/memory/status":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise MemoryError("Memory status request must be a JSON object.")
                enabled = parsed.get("enabled")
                cloud_sharing = parsed.get("cloudSharing")
                if enabled is not None and not isinstance(enabled, bool):
                    raise MemoryError("enabled must be a boolean.")
                if cloud_sharing is not None and not isinstance(cloud_sharing, bool):
                    raise MemoryError("cloudSharing must be a boolean.")
                if enabled is None and cloud_sharing is None:
                    raise MemoryError("enabled or cloudSharing is required.")
                self._send_json(200, _PERSONAL_MEMORY_STORE.set_status(
                    enabled if isinstance(enabled, bool) else None,
                    cloud_sharing if isinstance(cloud_sharing, bool) else None,
                ))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except MemoryError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/memory":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise MemoryError("Memory save request must be a JSON object.")
                if parsed.get("approved") is not True:
                    raise MemoryError("Saving memory requires explicit approval.")
                memory = _PERSONAL_MEMORY_STORE.save_memory(
                    parsed.get("category"),
                    parsed.get("title"),
                    parsed.get("content"),
                )
                self._send_json(201, {"memory": memory, "saved": True})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except MemoryError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        memory_update = re.fullmatch(r"/api/memory/([^/]+)", route)
        if memory_update:
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise MemoryError("Memory update request must be a JSON object.")
                if parsed.get("approved") is not True:
                    raise MemoryError("Updating memory requires explicit approval.")
                memory = _PERSONAL_MEMORY_STORE.update_memory(
                    memory_update.group(1),
                    parsed.get("category"),
                    parsed.get("title"),
                    parsed.get("content"),
                )
                self._send_json(200, {"memory": memory, "updated": True})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except MemoryError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/manager/tasks":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise PersonalManagerError("Task request must be a JSON object.")
                task = _PERSONAL_MANAGER_STORE.create_task(
                    parsed.get("title"),
                    parsed.get("description", ""),
                    parsed.get("priority", "medium"),
                    parsed.get("dueDate"),
                )
                self._send_json(201, {"task": task})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/manager/reminders":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise PersonalManagerError("Reminder request must be a JSON object.")
                reminder = _PERSONAL_MANAGER_STORE.create_reminder(
                    parsed.get("title"),
                    parsed.get("remindAt"),
                    parsed.get("description", ""),
                )
                self._send_json(201, {"reminder": reminder})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/manager/study":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise PersonalManagerError("Study-session request must be a JSON object.")
                session = _PERSONAL_MANAGER_STORE.create_study_session(
                    parsed.get("subject"),
                    parsed.get("topic"),
                    parsed.get("plannedDate"),
                    parsed.get("startTime"),
                    parsed.get("durationMinutes"),
                )
                self._send_json(201, {"studySession": session})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/documents/status":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict) or not isinstance(parsed.get("cloudSharing"), bool):
                    raise DocumentError("cloudSharing must be a boolean.")
                self._send_json(200, _DOCUMENT_STORE.set_cloud_sharing(parsed["cloudSharing"]))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except DocumentError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/documents/upload":
            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data"):
                self._send_json(415, {"error": "Multipart document upload is required."})
                return
            body = self._read_request_body(max_bytes=21 * 1024 * 1024)
            if getattr(self, "_request_rejected", False):
                return
            try:
                filename, content = self._parse_document_upload(content_type, body or b"")
                document = _DOCUMENT_STORE.upload(filename, content)
                self._send_json(201, {"document": document})
            except DocumentError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/documents/ask":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict):
                    raise DocumentError("Document question request must be a JSON object.")
                question = parsed.get("question")
                if not isinstance(question, str) or not question.strip():
                    raise DocumentError("A document question is required.")
                document_ids = parsed.get("documentIds")
                if document_ids is not None and (
                    not isinstance(document_ids, list)
                    or not all(isinstance(item, str) for item in document_ids)
                ):
                    raise DocumentError("documentIds must be a list of document IDs.")
                settings = _HYBRID_SETTINGS.status(
                    os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper()
                )
                provider_name = select_provider(
                    (
                        "document_summarization"
                        if re.search(r"\b(?:summari[sz]e|summary)\b", question, re.I)
                        else "document_question_answering"
                    ),
                    settings["preferredProvider"],
                    settings["automaticRouting"]
                    and not (
                        isinstance(parsed.get("provider"), str)
                        and parsed.get("provider").upper() in {"OLLAMA", "OPENAI"}
                    ),
                    parsed.get("provider"),
                    _OPENAI_PROVIDER.configured,
                )
                status = _DOCUMENT_STORE.status()
                if provider_name == "OPENAI" and not _OPENAI_PROVIDER.configured:
                    self._send_json(503, {"error": "OpenAI is not configured or available."})
                    return
                if provider_name == "OPENAI" and not status["cloudSharing"]:
                    self._send_json(403, {
                        "error": "Cloud document sharing is disabled. Enable it explicitly before sending document context to OpenAI.",
                    })
                    return
                chunks = _DOCUMENT_STORE.retrieve(
                    question.strip(),
                    document_ids if isinstance(document_ids, list) else None,
                )
                if not chunks:
                    self._send_json(200, {
                        "answer": "I couldn't find relevant text in the selected uploaded documents.",
                        "response": "I couldn't find relevant text in the selected uploaded documents.",
                        "provider": provider_name,
                        "sources": [],
                        "missingInformation": True,
                    })
                    return
                context = "\n\n".join(
                    f"[Source: {chunk['documentName']}" +
                    (f", page {chunk['pageNumber']}" if chunk["pageNumber"] is not None else "") +
                    f"]\n{chunk['text']}"
                    for chunk in chunks
                )
                prompt = _HYBRID_CONTEXT.compose(
                    "Answer only from the retrieved document content below. "
                    "Never invent facts. If the answer is unavailable, say so. "
                    "Distinguish document facts from general explanation and include source references.\n\n"
                    + "\n\nQuestion: "
                    + question.strip(),
                    {"documents": context},
                    provider_name,
                    {"documents"} if status["cloudSharing"] else set(),
                )
                if provider_name == "OPENAI":
                    answer = _tracked_provider_call(
                        provider_name,
                        lambda: _OPENAI_PROVIDER.chat(
                            prompt,
                            model=settings.get("selectedOpenAIModel") or None,
                        ),
                    )
                else:
                    answer = _tracked_provider_call(
                        provider_name,
                        lambda: _OLLAMA_PROVIDER.chat(
                            prompt,
                            settings.get("selectedOllamaModel") or None,
                        ),
                    )
                sources = [{
                    "documentId": chunk["documentId"],
                    "documentName": chunk["documentName"],
                    "pageNumber": chunk["pageNumber"],
                    "chunkIndex": chunk["chunkIndex"],
                    "similarity": chunk["similarity"],
                } for chunk in chunks]
                self._send_json(200, {
                    "answer": answer,
                    "response": answer,
                    "provider": provider_name,
                    "sources": sources,
                    "missingInformation": False,
                })
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except DocumentError as error:
                self._send_json(error.status_code, {"error": str(error)})
            except AIProviderError as error:
                self._send_json(502, {"error": str(error)})
            return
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
                settings = _HYBRID_SETTINGS.status(
                    os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper()
                )
                provider_name = select_provider(
                    "project_analysis",
                    settings["preferredProvider"],
                    settings["automaticRouting"],
                    parsed.get("provider"),
                    _OPENAI_PROVIDER.configured,
                )
                if provider_name == "OPENAI":
                    if not _OPENAI_PROVIDER.configured:
                        self._send_json(503, {"error": "OpenAI is not configured or available."})
                        return
                    if not settings["projectCloudSharing"]:
                        self._send_json(403, {
                            "error": (
                                "Project context sharing is disabled. Enable it in Advanced AI Settings "
                                "before sending local project context to OpenAI."
                            )
                        })
                        return
                    answer = _tracked_provider_call(
                        provider_name,
                        lambda: _OPENAI_PROVIDER.chat(
                            context,
                            model=settings.get("selectedOpenAIModel") or None,
                        ),
                    )
                else:
                    model = parsed.get("model")
                    answer = _tracked_provider_call(
                        provider_name,
                        lambda: _OLLAMA_PROVIDER.chat(
                            context,
                            settings.get("selectedOllamaModel")
                            or (model if isinstance(model, str) and model.strip() else None),
                        ),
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
        self._handle_update("PUT")

    def do_PATCH(self) -> None:
        self._handle_update("PATCH")

    def do_DELETE(self) -> None:
        if not self._check_origin():
            return
        route = urlsplit(self.path).path
        if route == "/api/memory":
            body = self._read_request_body()
            if getattr(self, "_request_rejected", False):
                return
            try:
                parsed = json.loads(body or b"{}")
                if not isinstance(parsed, dict) or parsed.get("confirmed") is not True:
                    raise MemoryError("Clearing all memories requires explicit confirmation.")
                count = _PERSONAL_MEMORY_STORE.clear()
                self._send_json(200, {"cleared": True, "count": count})
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Invalid JSON request body."})
            except MemoryError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        memory_match = re.fullmatch(r"/api/memory/([^/]+)", route)
        if memory_match:
            try:
                deleted = _PERSONAL_MEMORY_STORE.delete_memory(memory_match.group(1))
                self._send_json(200, {"deleted": deleted})
            except MemoryError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        task_match = re.fullmatch(r"/api/manager/tasks/([^/]+)", route)
        if task_match:
            try:
                self._send_json(200, {"deleted": _PERSONAL_MANAGER_STORE.delete_task(task_match.group(1))})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        reminder_match = re.fullmatch(r"/api/manager/reminders/([^/]+)", route)
        if reminder_match:
            try:
                self._send_json(200, {"deleted": _PERSONAL_MANAGER_STORE.delete_reminder(reminder_match.group(1))})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        study_match = re.fullmatch(r"/api/manager/study/([^/]+)", route)
        if study_match:
            try:
                self._send_json(200, {"deleted": _PERSONAL_MANAGER_STORE.delete_study_session(study_match.group(1))})
            except PersonalManagerError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        if route == "/api/smart-pc/history":
            try:
                count = _SMART_PC_STORE.clear_history()
                self._send_json(200, {"cleared": True, "count": count})
            except SmartPCError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        document_match = re.fullmatch(r"/api/documents/([^/]+)", route)
        if document_match:
            try:
                deleted = _DOCUMENT_STORE.delete_document(document_match.group(1))
                self._send_json(200, {"deleted": deleted})
            except DocumentError as error:
                self._send_json(error.status_code, {"error": str(error)})
            return
        self._send_json(404, {"error": "Unknown Python backend route."})

    def _handle_update(self, method: str) -> None:
        del method
        if not self._check_origin():
            return
        route = urlsplit(self.path).path
        body = self._read_request_body()
        if getattr(self, "_request_rejected", False):
            return
        try:
            parsed = json.loads(body or b"{}")
            if not isinstance(parsed, dict):
                raise PersonalManagerError("Update request must be a JSON object.")
            task_match = re.fullmatch(r"/api/manager/tasks/([^/]+)", route)
            if task_match:
                self._send_json(200, {"task": _PERSONAL_MANAGER_STORE.update_task(task_match.group(1), parsed)})
                return
            reminder_match = re.fullmatch(r"/api/manager/reminders/([^/]+)", route)
            if reminder_match:
                self._send_json(200, {"reminder": _PERSONAL_MANAGER_STORE.update_reminder(reminder_match.group(1), parsed)})
                return
            study_match = re.fullmatch(r"/api/manager/study/([^/]+)", route)
            if study_match:
                self._send_json(200, {"studySession": _PERSONAL_MANAGER_STORE.update_study_session(study_match.group(1), parsed)})
                return
            memory_match = re.fullmatch(r"/api/memory/([^/]+)", route)
            if memory_match:
                if parsed.get("approved") is not True:
                    raise MemoryError("Updating memory requires explicit approval.")
                memory = _PERSONAL_MEMORY_STORE.update_memory(
                    memory_match.group(1),
                    parsed.get("category"),
                    parsed.get("title"),
                    parsed.get("content"),
                )
                self._send_json(200, {"memory": memory, "updated": True})
                return
            self._send_json(404, {"error": "Unknown Python backend route."})
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON request body."})
        except (MemoryError, PersonalManagerError) as error:
            self._send_json(error.status_code, {"error": str(error)})

    def _handle_memory_update(self, method: str) -> None:
        del method
        if not self._check_origin():
            return
        route = urlsplit(self.path).path
        memory_match = re.fullmatch(r"/api/memory/([^/]+)", route)
        if not memory_match:
            self._send_json(404, {"error": "Unknown Python backend route."})
            return
        body = self._read_request_body()
        if getattr(self, "_request_rejected", False):
            return
        try:
            parsed = json.loads(body or b"{}")
            if not isinstance(parsed, dict):
                raise MemoryError("Memory update request must be a JSON object.")
            if parsed.get("approved") is not True:
                raise MemoryError("Updating memory requires explicit approval.")
            memory = _PERSONAL_MEMORY_STORE.update_memory(
                memory_match.group(1),
                parsed.get("category"),
                parsed.get("title"),
                parsed.get("content"),
            )
            self._send_json(200, {"memory": memory, "updated": True})
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Invalid JSON request body."})
        except MemoryError as error:
            self._send_json(error.status_code, {"error": str(error)})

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

        manager_show = re.search(
            r"\b(?:show|list|view|what(?:'s)?|which)\b.*\b(?:pending tasks?|tasks?|today(?:'s)? (?:plan|schedule)|overdue tasks?|my (?:work|schedule))\b",
            prompt,
            re.I,
        )
        if manager_show:
            tasks = _PERSONAL_MANAGER_STORE.list_tasks()
            now = datetime.now().astimezone()
            pending = [task for task in tasks if task["status"] == "pending"]
            overdue = [
                task for task in pending
                if task.get("dueDate") and _safe_manager_date(task["dueDate"]) < now
            ]
            if re.search(r"\boverdue\b", prompt, re.I):
                selected = overdue
                heading = "Overdue tasks"
            elif re.search(r"\bcompleted\b", prompt, re.I):
                selected = [task for task in tasks if task["status"] == "completed"]
                heading = "Completed tasks"
            else:
                selected = pending
                heading = "Pending tasks"
            lines = [f"{index}. {task['title']} ({task['priority']} priority)" for index, task in enumerate(selected, start=1)]
            answer = f"{heading}: " + ("None." if not lines else "\n" + "\n".join(lines))
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_PERSONAL_MANAGER",
            }

        today_request = re.search(r"\b(?:what should I work on today|today(?:'s)? (?:plan|schedule)|what is on my (?:plan|schedule) today)\b", prompt, re.I)
        if today_request:
            result = {
                "tasks": _PERSONAL_MANAGER_STORE.list_tasks(status="pending"),
                "studySessions": _PERSONAL_MANAGER_STORE.list_study_sessions(),
                "summary": _PERSONAL_MANAGER_STORE.status(),
            }
            today = datetime.now().astimezone().date().isoformat()
            selected_tasks = [
                task for task in result["tasks"]
                if not task.get("dueDate") or _safe_manager_date(task["dueDate"]).date().isoformat() == today
            ]
            sessions = [session for session in result["studySessions"] if session["plannedDate"] == today]
            lines = [f"- {task['title']} ({task['priority']})" for task in selected_tasks[:20]]
            session_lines = [f"- {session['subject']}: {session['topic']} at {session['startTime']} ({session['durationMinutes']} min)" for session in sessions]
            answer = "Today's plan:\n" + "\n".join(lines or ["- No tasks due today."])
            if session_lines:
                answer += "\nStudy sessions:\n" + "\n".join(session_lines)
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_PERSONAL_MANAGER",
            }

        create_task_match = re.search(
            r"^(?:please\s+)?(?:create|add|make)\s+(?:a\s+)?task\s+(?:to\s+)?(.+)$",
            prompt.strip(),
            re.I,
        )
        if create_task_match:
            try:
                task = _PERSONAL_MANAGER_STORE.create_task(create_task_match.group(1).strip())
                answer = f"Created task '{task['title']}' with medium priority."
                return {
                    "type": "ACTION_RESULT",
                    "action": {"type": "TASK_CREATED", "verified": True, "message": answer, "task": task},
                    "answer": answer,
                    "response": answer,
                    "provider": "PYTHON_PERSONAL_MANAGER",
                }
            except PersonalManagerError as error:
                return {
                    "type": "ACTION_RESULT",
                    "action": {"type": "TASK_CREATE_FAILED", "verified": False, "message": str(error)},
                    "answer": str(error),
                    "response": str(error),
                    "provider": "PYTHON_PERSONAL_MANAGER",
                }

        mark_task_match = re.search(
            r"^(?:please\s+)?mark\s+(?:the\s+)?(.+?)\s+(?:as\s+)?(?:completed|done)$",
            prompt.strip(),
            re.I,
        )
        if mark_task_match:
            title_fragment = mark_task_match.group(1).strip().casefold()
            task = next(
                (item for item in _PERSONAL_MANAGER_STORE.list_tasks()
                 if title_fragment in item["title"].casefold()),
                None,
            )
            if task:
                updated = _PERSONAL_MANAGER_STORE.update_task(task["id"], {"status": "completed"})
                answer = f"Marked task '{updated['title']}' as completed."
            else:
                answer = "I couldn't find a matching task to mark completed."
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_PERSONAL_MANAGER",
            }

        reminder_match = re.search(
            r"^(?:please\s+)?remind me(?: about)?(?: to)?\s+(.+)$",
            prompt.strip(),
            re.I,
        )
        if reminder_match:
            text = reminder_match.group(1).strip()
            time_match = re.search(r"\b(?:at\s+)?([01]?\d|2[0-3]):([0-5]\d)\b", text)
            if time_match:
                title = re.sub(r"\s+(?:at\s*)?[0-2]?\d:[0-5]\d$", "", text, flags=re.I).strip()
                now = datetime.now().astimezone()
                remind_at = now.replace(
                    hour=int(time_match.group(1)),
                    minute=int(time_match.group(2)),
                    second=0,
                    microsecond=0,
                )
                if remind_at <= now:
                    remind_at += timedelta(days=1)
                try:
                    reminder = _PERSONAL_MANAGER_STORE.create_reminder(title or text, remind_at.isoformat())
                    answer = f"Reminder set for {remind_at.strftime('%Y-%m-%d %H:%M')} local time while CLIRO is running."
                    return {
                        "type": "ACTION_RESULT",
                        "action": {"type": "REMINDER_CREATED", "verified": True, "message": answer, "reminder": reminder},
                        "answer": answer,
                        "response": answer,
                        "provider": "PYTHON_PERSONAL_MANAGER",
                    }
                except PersonalManagerError as error:
                    answer = str(error)
            else:
                answer = "Please include a specific reminder time in HH:MM format, for example: remind me to study at 18:30."
            return {
                "type": "AI_RESPONSE",
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_PERSONAL_MANAGER",
            }

        if re.search(r"\b(?:how much storage|storage available|free (?:disk|storage)|disk (?:space|usage)|available storage)\b", prompt, re.I):
            overview = get_system_overview()
            lines = ["Local storage summary:"]
            for volume in overview["volumes"]:
                lines.append(
                    f"- {volume['mount']}: "
                    f"{round(volume['freeBytes'] / (1024**3), 1)} GB free of "
                    f"{round(volume['totalBytes'] / (1024**3), 1)} GB"
                )
            answer = "\n".join(lines)
            return {"type": "AI_RESPONSE", "answer": answer, "response": answer, "provider": "PYTHON_SMART_PC"}

        if re.search(r"\b(?:show my running applications|running applications|which apps are running)\b", prompt, re.I):
            applications = get_applications()
            running = [app["name"] for app in applications if app["running"]]
            answer = "Running approved applications:\n" + ("\n".join(f"- {name}" for name in running) if running else "- None detected")
            return {"type": "AI_RESPONSE", "answer": answer, "response": answer, "provider": "PYTHON_SMART_PC"}

        if re.search(r"\b(?:prepare (?:my )?(?:development|dev)|open (?:my )?development workspace)\b", prompt, re.I):
            workflow = {
                "name": "Development workspace",
                "steps": [
                    {"type": "OPEN_APPLICATION", "application": "Visual Studio Code"},
                    {"type": "OPEN_FOLDER", "folder": "Projects"},
                ],
            }
            answer = "Prepared workflow proposal:\n- Open Visual Studio Code\n- Open the approved CLIRO projects folder\n\nExplicit approval is required before execution."
            return {
                "type": "ACTION_RESULT",
                "action": {
                    "type": "WORKFLOW_APPROVAL_REQUIRED",
                    "verified": False,
                    "workflow": workflow,
                    "message": answer,
                },
                "answer": answer,
                "response": answer,
                "provider": "PYTHON_SMART_PC",
            }

        file_request = re.search(r"\b(?:find|search for)\s+(?:my\s+)?([^\s]+)\s+files?\b", prompt, re.I)
        if file_request:
            try:
                roots = get_approved_roots()
                project_roots = [str(root) for root in roots if "CLIROProjects" in str(root) or "Cliro" in str(root)]
                root = project_roots[0] if project_roots else (str(roots[0]) if roots else "")
                extension = file_request.group(1).strip().lower()
                if not extension.startswith("."):
                    extension = "." + extension
                results = search_files(root, "", extension)
                names = [f"- {result['name']} ({result['path']})" for result in results[:20]]
                answer = "Matching approved files:\n" + ("\n".join(names) if names else "- No matching files found.")
            except SmartPCError as error:
                answer = str(error)
            return {"type": "AI_RESPONSE", "answer": answer, "response": answer, "provider": "PYTHON_SMART_PC"}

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

        task_category = classify_task(prompt)
        settings = _HYBRID_SETTINGS.status(
            os.environ.get("CLIRO_AI_PROVIDER", "OLLAMA").upper()
        )
        provider_name = select_provider(
            task_category,
            settings["preferredProvider"],
            settings["automaticRouting"],
            body.get("provider"),
            _OPENAI_PROVIDER.configured,
        )
        memory_context = retrieve_memory_context(
            _PERSONAL_MEMORY_STORE,
            prompt,
            provider_name,
        )
        memory_status = _PERSONAL_MEMORY_STORE.status()
        provider_prompt = _HYBRID_CONTEXT.compose(
            prompt,
            {"personal memory": memory_context},
            provider_name,
            {"personal memory"} if memory_status["cloudSharing"] else set(),
        )
        style_instructions = {
            "professional": "Use a professional, clear, and respectful communication style.",
            "friendly": "Use a friendly, warm, and conversational communication style.",
            "concise": "Answer concisely and prioritize the most useful information.",
            "detailed": "Give a thorough, well-structured explanation with useful context.",
        }
        language_instructions = {
            "en-IN": "Respond in clear English unless the user explicitly requests another language.",
            "ta-IN": "Respond in Tamil using Tamil script unless the user explicitly requests another language.",
            "tanglish": (
                "Respond in natural Tanglish: Tamil written in Latin script mixed with English, "
                "unless the user explicitly requests another language."
            ),
        }
        communication_style = body.get("communicationStyle")
        response_language = body.get("responseLanguage")
        if communication_style is not None and (
            not isinstance(communication_style, str) or communication_style not in style_instructions
        ):
            raise ChatRequestError("Unsupported communication style preference.")
        if response_language is not None and (
            not isinstance(response_language, str)
            or response_language not in {"auto", *language_instructions}
        ):
            raise ChatRequestError("Unsupported response language preference.")
        response_preferences = [
            instruction
            for value, mapping in (
                (communication_style, style_instructions),
                (response_language, language_instructions),
            )
            if value is not None and value != "auto"
            for instruction in [mapping[value]]
        ]
        if response_preferences:
            provider_prompt = (
                "User experience preferences (follow unless the user requests otherwise): "
                + " ".join(response_preferences)
                + "\n\n"
                + provider_prompt
            )
        requested_model = body.get("model")
        saved_model = settings.get("selectedOllamaModel")
        if provider_name == "OLLAMA" and saved_model:
            try:
                available_models = _OLLAMA_PROVIDER.list_models()
                models_discovered = True
            except AIProviderError:
                available_models = []
                models_discovered = False
            if models_discovered and saved_model not in available_models:
                raise ChatRequestError(
                    f"Selected Ollama model '{saved_model}' is unavailable. "
                    f"Available models: {', '.join(available_models[:12]) or 'none'}."
                )
        selected_model = saved_model or (
            requested_model if isinstance(requested_model, str) and requested_model.strip() else None
        )
        if not selected_model:
            try:
                available_models = _OLLAMA_PROVIDER.list_models()
            except AIProviderError:
                available_models = []
            selected_model = select_ollama_model(
                task_category,
                None,
                available_models,
                _OLLAMA_PROVIDER.configured_model,
            )

        def request_provider(name: str) -> str:
            if name == "OPENAI":
                return _tracked_provider_call(
                    name,
                    lambda: _OPENAI_PROVIDER.chat(
                        provider_prompt,
                        history,
                        settings.get("selectedOpenAIModel") or None,
                    ),
                )
            if on_chunk is not None:
                return _tracked_provider_call(
                    name,
                    lambda: _OLLAMA_PROVIDER.chat(
                        provider_prompt,
                        selected_model,
                        history,
                        on_chunk=on_chunk,
                    ),
                )
            return _tracked_provider_call(
                name,
                lambda: _OLLAMA_PROVIDER.chat(
                        provider_prompt,
                        selected_model,
                        history,
                ),
            )

        try:
            answer = request_provider(provider_name)
        except AIProviderError:
            may_fallback = (
                provider_name == "OLLAMA"
                and settings["cloudFallback"]
                and _OPENAI_PROVIDER.configured
                and not (memory_status["enabled"] and not memory_status["cloudSharing"])
            )
            if not may_fallback:
                raise
            provider_name = "OPENAI"
            answer = request_provider(provider_name)
        return {
            "type": "AI_RESPONSE",
            "answer": answer,
            "response": answer,
            "provider": provider_name,
            "model": (
                settings.get("selectedOpenAIModel") or _OPENAI_PROVIDER.configured_model
                if provider_name == "OPENAI"
                else selected_model
            ),
            "taskCategory": task_category,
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

    def _read_request_body(self, max_bytes: int = 16 * 1024 * 1024) -> bytes | None:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return None
        try:
            length = int(length_header)
        except ValueError:
            self._request_rejected = True
            self._send_json(400, {"error": "Invalid Content-Length header."})
            return None
        if length < 0 or length > max_bytes:
            self._request_rejected = True
            self._send_json(413, {"error": f"Request body exceeds the {max_bytes // (1024 * 1024)} MB limit."})
            return None
        return self.rfile.read(length)

    def _parse_document_upload(self, content_type: str, body: bytes) -> tuple[str, bytes]:
        message = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + content_type.encode("ascii", errors="replace") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
        )
        if not message.is_multipart():
            raise DocumentError("Document upload was not multipart.")
        for part in message.iter_parts():
            disposition = part.get("Content-Disposition", "")
            if 'name="file"' not in disposition:
                continue
            filename = part.get_filename()
            content = part.get_payload(decode=True)
            if filename is None or not isinstance(content, bytes):
                raise DocumentError("The upload must include a file field.")
            return filename, content
        raise DocumentError("The upload must include a file field.")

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
