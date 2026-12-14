from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import psutil

from computer_action_planner import authorize_computer_action_plan
from computer_action_runtime import execute_computer_action_plan
from permission_engine import PermissionEngine
from project_workspace import get_projects_root, list_projects


MAX_SEARCH_RESULTS = 200
MAX_LARGEST_FOLDERS = 30
APP_ALLOWLIST = (
    "Notepad",
    "Calculator",
    "Paint",
    "Task Manager",
    "File Explorer",
    "Google Chrome",
    "Microsoft Edge",
    "Visual Studio Code",
    "Antigravity",
    "Settings",
)


class SmartPCError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def smart_pc_file_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "CLIRO" / "smart_pc.json"
    return Path.home() / ".local" / "share" / "cliro" / "smart_pc.json"


def get_approved_roots() -> list[Path]:
    roots: list[Path] = []
    home = Path.home()
    for name in ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"):
        candidate = home / name
        if candidate.is_dir():
            roots.append(candidate.resolve())
    try:
        projects_root = get_projects_root().resolve()
        if projects_root.is_dir():
            roots.append(projects_root)
    except Exception:
        pass
    for project in list_projects():
        raw = project.get("path")
        if not isinstance(raw, str):
            continue
        candidate = Path(raw)
        if candidate.is_dir():
            roots.append(candidate.resolve())
    unique: list[Path] = []
    for root in roots:
        if root not in unique:
            unique.append(root)
    return unique


def is_approved_search_root(path: Path) -> bool:
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return False
    if not resolved.is_dir():
        return False
    for approved in get_approved_roots():
        if resolved == approved or approved in resolved.parents:
            return True
    return False


class SmartPCStore:
    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or smart_pc_file_path()

    def _load(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return {"version": 1, "history": [], "updatedAt": _now()}
        try:
            document = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {"version": 1, "history": [], "updatedAt": _now(), "_corrupted": True}
        if not isinstance(document, dict) or not isinstance(document.get("history"), list):
            return {"version": 1, "history": [], "updatedAt": _now(), "_corrupted": True}
        return document

    def _save(self, document: dict[str, Any]) -> None:
        document.pop("_corrupted", None)
        document["version"] = 1
        document["updatedAt"] = _now()
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.file_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.file_path)

    def log_action(
        self,
        action_name: str,
        operation: str,
        approval_status: str,
        execution_result: str,
        failure_reason: str = "",
    ) -> dict[str, Any]:
        document = self._load()
        if document.get("_corrupted"):
            raise SmartPCError("Smart PC action history is corrupted and was not overwritten.", 409)
        entry = {
            "id": str(__import__("uuid").uuid4()),
            "actionName": action_name,
            "timestamp": _now(),
            "operation": operation,
            "approvalStatus": approval_status,
            "executionResult": execution_result,
            "failureReason": failure_reason,
        }
        document["history"].insert(0, entry)
        document["history"] = document["history"][:500]
        self._save(document)
        return entry

    def history(self) -> list[dict[str, Any]]:
        document = self._load()
        return document["history"]

    def clear_history(self) -> int:
        document = self._load()
        count = len(document["history"])
        document["history"] = []
        self._save(document)
        return count

    def status(self) -> dict[str, Any]:
        document = self._load()
        return {
            "corrupted": document.get("_corrupted") is True,
            "historyCount": len(document["history"]),
            "approvedRoots": [str(root) for root in get_approved_roots()],
        }


def get_system_overview() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    battery = psutil.sensors_battery()
    volumes: list[dict[str, Any]] = []
    for partition in psutil.disk_partitions(all=False):
        if os.name == "nt" and "cdrom" in partition.opts.lower():
            continue
        try:
            usage = shutil.disk_usage(partition.mountpoint)
        except OSError:
            continue
        volumes.append({
            "mount": partition.mountpoint,
            "totalBytes": usage.total,
            "usedBytes": usage.used,
            "freeBytes": usage.free,
            "usagePercent": round((usage.used / usage.total) * 100, 1) if usage.total else None,
        })
    return {
        "status": "online",
        "os": f"{platform.system()} {platform.release()}",
        "cpuPercent": round(psutil.cpu_percent(interval=0.1), 1),
        "memory": {
            "totalBytes": memory.total,
            "usedBytes": memory.used,
            "availableBytes": memory.available,
            "usagePercent": round(memory.percent, 1),
        },
        "battery": {
            "percent": round(battery.percent, 1) if battery else None,
            "isCharging": battery.power_plugged if battery else None,
            "hasBattery": battery is not None,
        },
        "volumes": volumes,
        "network": {
            "interfaces": [
                {"name": name, "isUp": bool(stats.isup)}
                for name, stats in psutil.net_if_stats().items()
            ][:12]
        },
    }


def search_files(
    root: object,
    name: object = "",
    extension: object = "",
    modified_after: object = None,
) -> list[dict[str, Any]]:
    if not isinstance(root, str) or not root.strip():
        raise SmartPCError("An approved search root is required.")
    root_path = Path(root).expanduser()
    if not is_approved_search_root(root_path):
        raise SmartPCError("Search location is outside the approved user directories.", 403)
    name_text = name.strip().casefold() if isinstance(name, str) else ""
    extension_text = extension.strip().lower() if isinstance(extension, str) else ""
    if extension_text and not extension_text.startswith("."):
        extension_text = "." + extension_text
    modified_timestamp: float | None = None
    if modified_after:
        if not isinstance(modified_after, str):
            raise SmartPCError("modifiedAfter must be an ISO date.")
        try:
            modified_timestamp = datetime.fromisoformat(modified_after).timestamp()
        except ValueError as error:
            raise SmartPCError("modifiedAfter must be an ISO date.") from error

    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
    results: list[dict[str, Any]] = []
    try:
        for directory, directory_names, filenames in os.walk(root_path):
            directory_names[:] = [
                item for item in directory_names
                if item.lower() not in ignored and not item.startswith(".")
            ]
            for filename in filenames:
                path = Path(directory) / filename
                if name_text and name_text not in filename.casefold():
                    continue
                if extension_text and path.suffix.lower() != extension_text:
                    continue
                try:
                    stat = path.stat()
                    if modified_timestamp is not None and stat.st_mtime < modified_timestamp:
                        continue
                    results.append({
                        "path": str(path),
                        "name": filename,
                        "extension": path.suffix.lower(),
                        "sizeBytes": stat.st_size,
                        "modifiedAt": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
                        "isDirectory": False,
                    })
                except OSError:
                    continue
                if len(results) >= MAX_SEARCH_RESULTS:
                    return results
    except OSError as error:
        raise SmartPCError(f"Search could not be completed: {error}", 500) from error
    return results


def search_folders(root: object, name: object = "") -> list[dict[str, Any]]:
    if not isinstance(root, str):
        raise SmartPCError("An approved search root is required.")
    root_path = Path(root).expanduser()
    if not is_approved_search_root(root_path):
        raise SmartPCError("Search location is outside the approved user directories.", 403)
    name_text = name.strip().casefold() if isinstance(name, str) else ""
    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
    results: list[dict[str, Any]] = []
    for directory, directory_names, _filenames in os.walk(root_path):
        directory_names[:] = [item for item in directory_names if item.lower() not in ignored]
        for folder_name in directory_names:
            if name_text and name_text not in folder_name.casefold():
                continue
            path = Path(directory) / folder_name
            try:
                stat = path.stat()
                results.append({
                    "path": str(path),
                    "name": folder_name,
                    "extension": "",
                    "sizeBytes": stat.st_size,
                    "modifiedAt": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
                    "isDirectory": True,
                })
            except OSError:
                continue
            if len(results) >= MAX_SEARCH_RESULTS:
                return results
    return results


def get_largest_folders(root: object) -> list[dict[str, Any]]:
    if not isinstance(root, str):
        raise SmartPCError("An approved folder is required.")
    root_path = Path(root).expanduser()
    if not is_approved_search_root(root_path):
        raise SmartPCError("Storage scan location is outside the approved user directories.", 403)
    candidates: list[dict[str, Any]] = []
    ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
    for child in root_path.iterdir():
        if not child.is_dir() or child.name.lower() in ignored:
            continue
        total = 0
        try:
            for directory, directory_names, filenames in os.walk(child):
                directory_names[:] = [item for item in directory_names if item.lower() not in ignored]
                for filename in filenames:
                    try:
                        total += (Path(directory) / filename).stat().st_size
                    except OSError:
                        continue
                    if total > 50 * 1024 * 1024 * 1024:
                        break
        except OSError:
            continue
        candidates.append({"path": str(child), "name": child.name, "sizeBytes": total})
    candidates.sort(key=lambda item: item["sizeBytes"], reverse=True)
    return candidates[:MAX_LARGEST_FOLDERS]


def get_applications() -> list[dict[str, Any]]:
    applications: list[dict[str, Any]] = []
    for name in APP_ALLOWLIST:
        executable = None
        try:
            from computer_action_runtime import _find_application_executable
            executable = _find_application_executable(name)
        except Exception:
            executable = None
        running = False
        try:
            from computer_action_runtime import _find_matching_windows
            running = bool(_find_matching_windows(name))
        except Exception:
            running = False
        applications.append({
            "name": name,
            "installed": executable is not None or name in {"File Explorer", "Settings"},
            "running": running,
        })
    return applications


def open_approved_file(path: object, approval_granted: bool) -> dict[str, Any]:
    if not approval_granted:
        return {"verified": False, "type": "APPROVAL_REQUIRED", "message": "File opening requires explicit approval."}
    if not isinstance(path, str):
        return {"verified": False, "type": "INVALID_PATH", "message": "A valid file path is required."}
    candidate = Path(path).expanduser()
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return {"verified": False, "type": "FILE_NOT_FOUND", "message": "The selected file does not exist."}
    approved = False
    for root in get_approved_roots():
        if resolved == root or root in resolved.parents:
            approved = True
            break
    if not approved or not resolved.is_file():
        return {"verified": False, "type": "PERMISSION_DENIED", "message": "The file is outside approved directories."}
    if resolved.suffix.lower() in {".exe", ".com", ".bat", ".cmd", ".msi", ".ps1", ".vbs", ".scr"}:
        return {"verified": False, "type": "PERMISSION_DENIED", "message": "Executable files cannot be opened."}
    try:
        os.startfile(str(resolved))
        return {"verified": True, "type": "FILE_OPENED", "message": f"Opened {resolved.name}."}
    except OSError as error:
        return {"verified": False, "type": "ACTION_FAILED", "message": str(error)}


def reveal_approved_file(path: object, approval_granted: bool) -> dict[str, Any]:
    if not approval_granted:
        return {"verified": False, "type": "APPROVAL_REQUIRED", "message": "Reveal in Explorer requires explicit approval."}
    if not isinstance(path, str):
        return {"verified": False, "type": "INVALID_PATH", "message": "A valid file path is required."}
    candidate = Path(path).expanduser()
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        return {"verified": False, "type": "FILE_NOT_FOUND", "message": "The selected file does not exist."}
    if not any(root == resolved or root in resolved.parents for root in get_approved_roots()) or not resolved.is_file():
        return {"verified": False, "type": "PERMISSION_DENIED", "message": "The file is outside approved directories."}
    try:
        subprocess.Popen(["explorer.exe", f"/select,{resolved}"], shell=False, close_fds=True)
        return {"verified": True, "type": "FILE_REVEALED", "message": f"Revealed {resolved.name} in File Explorer."}
    except OSError as error:
        return {"verified": False, "type": "ACTION_FAILED", "message": str(error)}


def validate_workflow(name: str, approved: bool = False) -> dict[str, Any] | None:
    normalized = name.strip().casefold()
    if normalized in {"development workspace", "prepare development workspace", "prepare my development workspace"}:
        if not approved:
            return {
                "name": "Development workspace",
                "sensitive": True,
                "steps": [
                    {"type": "OPEN_APPLICATION", "application": "Visual Studio Code"},
                    {"type": "OPEN_FOLDER", "folder": "Projects"},
                ],
            }
        return {
            "name": "Development workspace",
            "sensitive": True,
            "steps": [
                {"type": "OPEN_APPLICATION", "application": "Visual Studio Code"},
                {"type": "OPEN_FOLDER", "folder": "Projects"},
            ],
        }
    if normalized in {"study workspace", "prepare study workspace"}:
        return {
            "name": "Study workspace",
            "sensitive": False,
            "steps": [{"type": "OPEN_APPLICATION", "application": "Calculator"}],
        }
    return None


def execute_workflow(
    name: str,
    approval_granted: bool,
    permission_engine: PermissionEngine,
    history_store: SmartPCStore,
) -> dict[str, Any]:
    workflow = validate_workflow(name)
    if workflow is None:
        raise SmartPCError("Unknown workflow.")
    if workflow["sensitive"] and not approval_granted:
        return {
            "verified": False,
            "type": "WORKFLOW_APPROVAL_REQUIRED",
            "workflow": workflow,
            "message": "This workflow requires explicit approval before it runs.",
        }

    results: list[dict[str, Any]] = []
    for step in workflow["steps"]:
        plan = {"actions": [step]}
        if not authorize_computer_action_plan(plan, approval_granted, permission_engine):
            result = {"verified": False, "type": "PERMISSION_DENIED", "message": "Workflow step permission denied.", "step": step}
        else:
            result = execute_computer_action_plan(plan)
            result["step"] = step
        results.append(result)
        try:
            history_store.log_action(
                "WORKFLOW_STEP",
                workflow["name"],
                "APPROVED" if approval_granted else "DENIED",
                "SUCCESS" if result.get("verified") else "FAILED",
                "" if result.get("verified") else result.get("message", ""),
            )
        except SmartPCError:
            pass
        if not result.get("verified"):
            break
    return {
        "verified": all(result.get("verified") is True for result in results),
        "type": "WORKFLOW_COMPLETED" if all(result.get("verified") is True for result in results) else "WORKFLOW_FAILED",
        "workflow": workflow,
        "results": results,
        "message": "Workflow completed." if all(result.get("verified") is True for result in results) else "Workflow stopped after a failed step.",
    }
