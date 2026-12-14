from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class PermissionLevel(IntEnum):
    SAFE_READ = 0
    LOW_RISK = 1
    APPROVAL_REQUIRED = 2
    HIGH_RISK = 3
    BLOCKED = 4


@dataclass(frozen=True)
class ToolAction:
    name: str
    level: PermissionLevel
    description: str
    approval_granted: bool = False


class PermissionEngine:
    def check_permission(self, action: ToolAction) -> bool:
        if action.level in (PermissionLevel.BLOCKED, PermissionLevel.HIGH_RISK):
            return False
        if action.level in (PermissionLevel.SAFE_READ, PermissionLevel.LOW_RISK):
            return True
        return (
            action.level == PermissionLevel.APPROVAL_REQUIRED
            and action.approval_granted is True
        )


def required_permission(action_type: str, key: str | None = None) -> PermissionLevel:
    if action_type in (
        "CLOSE_APPLICATION",
        "CLOSE_FOREGROUND_WINDOW",
        "MINIMIZE_ALL_WINDOWS",
        "LOCK_WORKSTATION",
    ):
        return PermissionLevel.APPROVAL_REQUIRED
    if action_type == "PRESS_KEY":
        if key == "CTRL_V":
            return PermissionLevel.APPROVAL_REQUIRED
        if key in {"VOLUME_UP", "VOLUME_DOWN"}:
            return PermissionLevel.LOW_RISK
    if action_type in {
        "OPEN_APPLICATION",
        "OPEN_FOLDER",
        "FOCUS_APPLICATION",
        "TYPE_TEXT",
        "PRESS_KEY",
    }:
        return PermissionLevel.LOW_RISK
    return PermissionLevel.BLOCKED
