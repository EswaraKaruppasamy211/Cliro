from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


STATUSES = {"pending", "completed"}
PRIORITIES = {"low", "medium", "high"}
MAX_TITLE_CHARS = 160
MAX_DESCRIPTION_CHARS = 4000


class PersonalManagerError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def manager_file_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "CLIRO" / "personal_manager.json"
    return Path.home() / ".local" / "share" / "cliro" / "personal_manager.json"


def _now() -> datetime:
    return datetime.now().astimezone()


def _iso(value: datetime) -> str:
    return value.isozone if hasattr(value, "isozone") else value.isoformat()


def _empty_document() -> dict[str, Any]:
    now = _now().isoformat()
    return {
        "version": 1,
        "tasks": [],
        "reminders": [],
        "studySessions": [],
        "updatedAt": now,
    }


def _parse_datetime(value: object, field: str = "date") -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise PersonalManagerError(f"{field} is required.")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as error:
        raise PersonalManagerError(f"{field} must be an ISO-8601 date or local date-time.") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_now().tzinfo)
    return parsed


def _optional_datetime(value: object, field: str) -> str | None:
    if value is None or value == "":
        return None
    return _parse_datetime(value, field).isoformat()


def _validate_text(value: object, field: str, limit: int, required: bool = True) -> str:
    if not isinstance(value, str) or not value.strip():
        if required:
            raise PersonalManagerError(f"{field} is required.")
        return ""
    value = value.strip()
    if len(value) > limit:
        raise PersonalManagerError(f"{field} cannot exceed {limit} characters.")
    return value


class PersonalManagerStore:
    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or manager_file_path()

    def _load(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return _empty_document()
        try:
            document = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {"_corrupted": True, **_empty_document()}
        if not isinstance(document, dict):
            return {"_corrupted": True, **_empty_document()}
        document.setdefault("tasks", [])
        document.setdefault("reminders", [])
        document.setdefault("studySessions", [])
        document["version"] = 1
        if not all(isinstance(document[key], list) for key in ("tasks", "reminders", "studySessions")):
            return {"_corrupted": True, **_empty_document()}
        return document

    def _save(self, document: dict[str, Any]) -> None:
        document.pop("_corrupted", None)
        document["updatedAt"] = _now().isoformat()
        document["version"] = 1
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.file_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.file_path)

    def status(self) -> dict[str, Any]:
        document = self._load()
        tasks = document["tasks"]
        reminders = document["reminders"]
        sessions = document["studySessions"]
        now = _now()
        today = now.date()
        pending = [task for task in tasks if task.get("status") == "pending"]
        completed = [task for task in tasks if task.get("status") == "completed"]
        overdue = [
            task for task in pending
            if task.get("dueDate")
            and _safe_datetime(task["dueDate"], now.tzinfo) < now
        ]
        today_tasks = [
            task for task in tasks
            if task.get("dueDate")
            and _safe_datetime(task["dueDate"], now.tzinfo).date() == today
        ]
        progress = round((len(completed) / len(tasks) * 100), 1) if tasks else 0.0
        return {
            "timezone": now.tzname() or "Local",
            "tasks": {"total": len(tasks), "pending": len(pending), "completed": len(completed), "overdue": len(overdue)},
            "reminders": {"total": len(reminders), "due": len(self.due_reminders())},
            "studySessions": {"total": len(sessions), "today": len([s for s in sessions if s.get("plannedDate") == today.isoformat()])},
            "todayTaskCount": len(today_tasks),
            "progressPercent": progress,
            "corrupted": document.get("_corrupted") is True,
        }

    def list_tasks(self, status: str | None = None, priority: str | None = None) -> list[dict[str, Any]]:
        document = self._load()
        tasks = document["tasks"]
        if status:
            if status not in STATUSES:
                raise PersonalManagerError("Task status filter is invalid.")
            tasks = [task for task in tasks if task.get("status") == status]
        if priority:
            if priority not in PRIORITIES:
                raise PersonalManagerError("Task priority filter is invalid.")
            tasks = [task for task in tasks if task.get("priority") == priority]
        return sorted(tasks, key=lambda item: (item.get("dueDate") or "9999", item.get("createdAt", "")))

    def create_task(self, title: object, description: object = "", priority: object = "medium", due_date: object = None) -> dict[str, Any]:
        title = _validate_text(title, "title", MAX_TITLE_CHARS)
        description = _validate_text(description, "description", MAX_DESCRIPTION_CHARS, required=False)
        priority = priority if isinstance(priority, str) else "medium"
        priority = priority.lower()
        if priority not in PRIORITIES:
            raise PersonalManagerError("Priority must be low, medium, or high.")
        task = {
            "id": str(uuid4()),
            "title": title,
            "description": description,
            "status": "pending",
            "priority": priority,
            "createdAt": _now().isoformat(),
            "dueDate": _optional_datetime(due_date, "dueDate"),
        }
        document = self._load()
        if document.get("_corrupted"):
            raise PersonalManagerError("Personal manager storage is corrupted. It was not overwritten.", 409)
        document["tasks"].append(task)
        self._save(document)
        return task

    def update_task(self, task_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        document = self._load()
        for index, task in enumerate(document["tasks"]):
            if task.get("id") != task_id:
                continue
            if "title" in changes:
                task["title"] = _validate_text(changes["title"], "title", MAX_TITLE_CHARS)
            if "description" in changes:
                task["description"] = _validate_text(changes["description"], "description", MAX_DESCRIPTION_CHARS, required=False)
            if "status" in changes:
                status = changes["status"]
                if status not in STATUSES:
                    raise PersonalManagerError("Task status must be pending or completed.")
                task["status"] = status
            if "priority" in changes:
                priority = changes["priority"].lower() if isinstance(changes["priority"], str) else ""
                if priority not in PRIORITIES:
                    raise PersonalManagerError("Priority must be low, medium, or high.")
                task["priority"] = priority
            if "dueDate" in changes:
                task["dueDate"] = _optional_datetime(changes["dueDate"], "dueDate")
            task["updatedAt"] = _now().isoformat()
            document["tasks"][index] = task
            self._save(document)
            return task
        raise PersonalManagerError("Task not found.", 404)

    def delete_task(self, task_id: str) -> bool:
        document = self._load()
        remaining = [task for task in document["tasks"] if task.get("id") != task_id]
        if len(remaining) == len(document["tasks"]):
            raise PersonalManagerError("Task not found.", 404)
        document["tasks"] = remaining
        self._save(document)
        return True

    def list_reminders(self) -> list[dict[str, Any]]:
        document = self._load()
        return sorted(document["reminders"], key=lambda item: item.get("remindAt", ""))

    def create_reminder(self, title: object, remind_at: object, description: object = "") -> dict[str, Any]:
        reminder = {
            "id": str(uuid4()),
            "title": _validate_text(title, "title", MAX_TITLE_CHARS),
            "description": _validate_text(description, "description", MAX_DESCRIPTION_CHARS, required=False),
            "remindAt": _parse_datetime(remind_at, "remindAt").isoformat(),
            "status": "pending",
            "createdAt": _now().isoformat(),
            "notifiedAt": None,
        }
        document = self._load()
        if document.get("_corrupted"):
            raise PersonalManagerError("Personal manager storage is corrupted. It was not overwritten.", 409)
        document["reminders"].append(reminder)
        self._save(document)
        return reminder

    def update_reminder(self, reminder_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        document = self._load()
        for index, reminder in enumerate(document["reminders"]):
            if reminder.get("id") != reminder_id:
                continue
            if "title" in changes:
                reminder["title"] = _validate_text(changes["title"], "title", MAX_TITLE_CHARS)
            if "description" in changes:
                reminder["description"] = _validate_text(changes["description"], "description", MAX_DESCRIPTION_CHARS, required=False)
            if "remindAt" in changes:
                reminder["remindAt"] = _parse_datetime(changes["remindAt"], "remindAt").isoformat()
                reminder["notifiedAt"] = None
            if "status" in changes:
                if changes["status"] not in {"pending", "completed"}:
                    raise PersonalManagerError("Reminder status must be pending or completed.")
                reminder["status"] = changes["status"]
            reminder["updatedAt"] = _now().isoformat()
            document["reminders"][index] = reminder
            self._save(document)
            return reminder
        raise PersonalManagerError("Reminder not found.", 404)

    def delete_reminder(self, reminder_id: str) -> bool:
        document = self._load()
        remaining = [item for item in document["reminders"] if item.get("id") != reminder_id]
        if len(remaining) == len(document["reminders"]):
            raise PersonalManagerError("Reminder not found.", 404)
        document["reminders"] = remaining
        self._save(document)
        return True

    def due_reminders(self) -> list[dict[str, Any]]:
        document = self._load()
        now = _now()
        due = []
        for reminder in document["reminders"]:
            if reminder.get("status") != "pending" or reminder.get("notifiedAt"):
                continue
            due_at = _safe_datetime(reminder.get("remindAt"), now.tzinfo)
            if due_at <= now:
                due.append(reminder)
        return due

    def acknowledge_due_reminders(self) -> list[dict[str, Any]]:
        document = self._load()
        now = _now()
        due = []
        changed = False
        for reminder in document["reminders"]:
            if reminder.get("status") != "pending" or reminder.get("notifiedAt"):
                continue
            if _safe_datetime(reminder.get("remindAt"), now.tzinfo) <= now:
                reminder["notifiedAt"] = now.isoformat()
                due.append({**reminder})
                changed = True
        if changed:
            self._save(document)
        return due

    def list_study_sessions(self) -> list[dict[str, Any]]:
        document = self._load()
        return sorted(document["studySessions"], key=lambda item: (item.get("plannedDate", ""), item.get("startTime", "")))

    def create_study_session(self, subject: object, topic: object, planned_date: object, start_time: object, duration_minutes: object) -> dict[str, Any]:
        subject = _validate_text(subject, "subject", 120)
        topic = _validate_text(topic, "topic", 400)
        planned = _parse_datetime(planned_date, "plannedDate")
        if isinstance(start_time, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", start_time):
            start = start_time
        else:
            raise PersonalManagerError("startTime must use HH:MM.")
        if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, (int, float)):
            raise PersonalManagerError("durationMinutes must be a positive number.")
        duration = int(duration_minutes)
        if duration < 1 or duration > 1440:
            raise PersonalManagerError("durationMinutes must be between 1 and 1440.")
        session = {
            "id": str(uuid4()),
            "subject": subject,
            "topic": topic,
            "plannedDate": planned.date().isoformat(),
            "startTime": start,
            "durationMinutes": duration,
            "status": "pending",
            "createdAt": _now().isoformat(),
        }
        document = self._load()
        if document.get("_corrupted"):
            raise PersonalManagerError("Personal manager storage is corrupted. It was not overwritten.", 409)
        document["studySessions"].append(session)
        self._save(document)
        return session

    def update_study_session(self, session_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        document = self._load()
        for index, session in enumerate(document["studySessions"]):
            if session.get("id") != session_id:
                continue
            if "subject" in changes:
                session["subject"] = _validate_text(changes["subject"], "subject", 120)
            if "topic" in changes:
                session["topic"] = _validate_text(changes["topic"], "topic", 400)
            if "plannedDate" in changes:
                session["plannedDate"] = _parse_datetime(changes["plannedDate"], "plannedDate").date().isoformat()
            if "startTime" in changes:
                if not isinstance(changes["startTime"], str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", changes["startTime"]):
                    raise PersonalManagerError("startTime must use HH:MM.")
                session["startTime"] = changes["startTime"]
            if "durationMinutes" in changes:
                duration = changes["durationMinutes"]
                if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not 1 <= int(duration) <= 1440:
                    raise PersonalManagerError("durationMinutes must be between 1 and 1440.")
                session["durationMinutes"] = int(duration)
            if "status" in changes:
                if changes["status"] not in STATUSES:
                    raise PersonalManagerError("Study session status must be pending or completed.")
                session["status"] = changes["status"]
            session["updatedAt"] = _now().isoformat()
            document["studySessions"][index] = session
            self._save(document)
            return session
        raise PersonalManagerError("Study session not found.", 404)

    def delete_study_session(self, session_id: str) -> bool:
        document = self._load()
        remaining = [item for item in document["studySessions"] if item.get("id") != session_id]
        if len(remaining) == len(document["studySessions"]):
            raise PersonalManagerError("Study session not found.", 404)
        document["studySessions"] = remaining
        self._save(document)
        return True


def _safe_datetime(value: object, fallback_tz: timezone | None = None) -> datetime:
    if not isinstance(value, str):
        return datetime.min.replace(tzinfo=_now().tzinfo)
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=fallback_tz or _now().tzinfo)
        return parsed
    except ValueError:
        return datetime.min.replace(tzinfo=_now().tzinfo)
