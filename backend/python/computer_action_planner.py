from __future__ import annotations

import re
from typing import Any

from permission_engine import PermissionEngine, ToolAction, required_permission


_FOLDER_NAMES = {
    "desktop": "Desktop",
    "documents": "Documents",
    "downloads": "Downloads",
    "pictures": "Pictures",
    "music": "Music",
    "videos": "Videos",
    "projects": "Projects",
    "cliro": "CLIRO",
}
_FOLDER_ALIASES = {
    "project folder": "CLIRO",
    "my project": "CLIRO",
    "project": "CLIRO",
    "my project folder": "CLIRO",
    "cliro project": "CLIRO",
    "tms project": "TMS",
}
_APPLICATION_ALIASES = {
    "notepad": "Notepad",
    "windows notepad": "Notepad",
    "notepad.exe": "Notepad",
    "calculator": "Calculator",
    "windows calculator": "Calculator",
    "calc": "Calculator",
    "chrome": "Google Chrome",
    "google chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "microsoft edge": "Microsoft Edge",
    "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
    "antigravity": "Antigravity",
    "google antigravity": "Antigravity",
    "explorer": "File Explorer",
    "file explorer": "File Explorer",
    "windows explorer": "File Explorer",
    "paint": "Paint",
    "microsoft paint": "Paint",
    "mspaint": "Paint",
    "terminal": "Windows Terminal",
    "windows terminal": "Windows Terminal",
    "command prompt": "Command Prompt",
    "cmd": "Command Prompt",
    "powershell": "PowerShell",
    "settings": "Settings",
    "task manager": "Task Manager",
}
_KEY_ALIASES = {
    "enter": "ENTER",
    "return": "ENTER",
    "escape": "ESCAPE",
    "esc": "ESCAPE",
    "tab": "TAB",
    "backspace": "BACKSPACE",
    "ctrl+c": "CTRL_C",
    "control+c": "CTRL_C",
    "ctrl+v": "CTRL_V",
    "control+v": "CTRL_V",
    "ctrl+a": "CTRL_A",
    "control+a": "CTRL_A",
    "ctrl+l": "CTRL_L",
    "control+l": "CTRL_L",
    "alt+tab": "ALT_TAB",
    "windows key": "WINDOWS",
    "the windows key": "WINDOWS",
}


def _clean_entity(value: str) -> str:
    return re.sub(r"[?.!,;]+$", "", value.strip().strip("\"'")).strip()


def _application_name(value: str) -> str | None:
    cleaned = re.sub(r"\s+application$", "", re.sub(r"^(?:my|the)\s+", "", _clean_entity(value), flags=re.I), flags=re.I).strip()
    return _APPLICATION_ALIASES.get(cleaned.lower(), cleaned or None)


def _folder_name(value: str) -> str | None:
    cleaned = re.sub(r"^folder\s+(?:named|called)\s+", "", re.sub(r"\s+folder$", "", re.sub(r"^(?:(?:my|the|a|an)\s+)+", "", _clean_entity(value), flags=re.I), flags=re.I), flags=re.I).strip()
    return _FOLDER_NAMES.get(cleaned.lower()) or _FOLDER_ALIASES.get(cleaned.lower()) or cleaned or None


def _open_action(value: str) -> dict[str, str] | None:
    requested = re.sub(r"^(?:my|the)\s+", "", _clean_entity(value), flags=re.I).strip()
    if not requested:
        return None
    if re.match(r"^(?:[a-z]:\\|\\\\)", requested, re.I):
        return {"type": "OPEN_FOLDER", "folder": requested}
    folder_match = re.match(
        r"^(?:the\s+)?(?:folder\s+(?:named|called)\s+)?(.+?)(?:\s+folder)?$",
        requested,
        re.I,
    )
    folder_candidate = folder_match.group(1).strip() if folder_match else requested
    normalized_folder = _FOLDER_NAMES.get(folder_candidate.lower())
    if normalized_folder and (
        re.search(r"\bfolder\b", requested, re.I)
        or normalized_folder.lower() in {"desktop", "documents", "downloads", "pictures", "music", "videos", "projects"}
    ):
        return {"type": "OPEN_FOLDER", "folder": normalized_folder}
    if re.search(r"\bfolder\b", requested, re.I):
        name = _folder_name(requested)
        return {"type": "OPEN_FOLDER", "folder": name} if name else None
    application = _application_name(requested)
    return {"type": "OPEN_APPLICATION", "application": application} if application else None


def _action(action_type: str, **fields: str) -> dict[str, str]:
    return {"type": action_type, **fields}


def plan_computer_action(prompt: str) -> dict[str, Any] | None:
    normalized = re.sub(r"\s+", " ", prompt.strip())
    if not normalized:
        return None

    is_message_request = re.match(
        r"^(?:please\s+)?(?:(?:can|could|will)\s+you\s+)?(?:(?:open|launch|start)\s+)?(?:send|message|text|whatsapp)\b",
        normalized,
        re.I,
    )
    mentions_whatsapp = re.search(r"\b(?:whatsapp|whats\s+app)\b", normalized, re.I)
    requests_send = re.search(r"\b(?:send|message|text)\b", normalized, re.I)
    if is_message_request and mentions_whatsapp and requests_send:
        return {
            "action_type": "ACTION_UNAVAILABLE",
            "unsupported": (
                "I did not send any WhatsApp message. CLIRO cannot access WhatsApp contacts or verify delivery. "
                "Use the WhatsApp composer to enter the recipient's international phone number, review the draft, "
                "and press Send in WhatsApp."
            )
        }

    if (
        re.match(r"^(?:(?:run|execute|launch)\s+)?(?:cmd(?:\.exe)?|powershell(?:\.exe)?|pwsh|taskkill(?:\.exe)?|format|reg(?:\.exe)?|(?:del|erase|rmdir|rd)\b)", normalized, re.I)
        or re.search(r"\b(?:force[- ]?kill|taskkill\b|delete\s+(?:(?:all|the)\s+)?(?:files?|folders?|directories?|drives?)|remove\s+(?:files?|folders?|directories?)|format\s+(?:the\s+)?drive|modify\s+the\s+registry)\b", normalized, re.I)
    ):
        return {"unsupported": "I cannot execute shell commands, force-kill processes, delete files, format drives, or modify the registry."}

    if re.match(r"^(?:click|double[- ]click|right[- ]click|scroll(?:\s+(?:up|down))?)\b", normalized, re.I):
        return {"unsupported": "Mouse control is unavailable because CLIRO does not yet have a verified semantic UI target. No click or scroll was attempted."}

    key_match = re.match(r"^(?:please\s+)?press\s+(.+?)\s*[?.!]*$", normalized, re.I)
    if key_match:
        key = _KEY_ALIASES.get(_clean_entity(key_match.group(1)).lower())
        return {"actions": [_action("PRESS_KEY", key=key)]} if key else {
            "unsupported": "That keyboard action is not in CLIRO’s fixed safe-key allowlist. No key was sent."
        }

    if re.match(r"^(?:please\s+)?(?:close|exit)\s+(?:(?:the|this|current)\s+)*(?:folder|file explorer|explorer|window)\s*[?.!]*$", normalized, re.I) or re.match(
        r"^(?:please\s+)?(?:close|exit)\s+(?:(?:this|the current|current)\s+)?(?:window|application|app|it)\s*[?.!]*$",
        normalized,
        re.I,
    ):
        return {"actions": [_action("CLOSE_FOREGROUND_WINDOW")]}

    close_match = re.match(r"^(?:please\s+)?(?:close|exit)\s+(.+?)\s*[?.!]*$", normalized, re.I)
    if close_match:
        target = re.sub(r"^(?:the|my)\s+", "", _clean_entity(close_match.group(1)), flags=re.I)
        if target.lower() in {"it", "this", "this application"}:
            return {"actions": [_action("CLOSE_FOREGROUND_WINDOW")]}
        application = _application_name(target)
        return {"actions": [_action("CLOSE_APPLICATION", application=application)]} if application else None

    focus_match = re.match(r"^(?:please\s+)?(?:focus|switch to|bring)\s+(?:(?:the|window for)\s+)?(.+?)(?:\s+to the front)?\s*[?.!]*$", normalized, re.I)
    if focus_match:
        application = _application_name(focus_match.group(1))
        return {"actions": [_action("FOCUS_APPLICATION", application=application)]} if application else None

    calculator = re.match(
        r"^(?:please\s+)?(?:(?:could|can)\s+you\s+)?(?:open|launch|start)\s+(calculator|calc|windows calculator)\s+(?:and\s+then|then|and)\s+(?:calculate|compute)\s+(.+?)\s*[?.!]*$",
        normalized,
        re.I,
    )
    if calculator:
        expression = calculator.group(2)
        for pattern, replacement in (
            (r"\bplus\b", "+"),
            (r"\bminus\b", "-"),
            (r"\btimes\b|\bmultiplied by\b", "*"),
            (r"\bdivided by\b|\bover\b", "/"),
        ):
            expression = re.sub(pattern, replacement, expression, flags=re.I)
        expression = re.sub(r"\s+", "", expression)
        if not re.fullmatch(r"[\d.+*/()\-]{1,80}", expression) or not re.search(r"\d", expression):
            return {"unsupported": "The calculator expression contains unsupported characters. No application was opened and no input was sent."}
        return {"actions": [
            _action("OPEN_APPLICATION", application="Calculator"),
            _action("FOCUS_APPLICATION", application="Calculator"),
            _action("TYPE_TEXT", text=expression),
            _action("PRESS_KEY", key="ENTER"),
        ]}

    browser_search = re.match(
        r"^(?:please\s+)?(?:(?:could|can)\s+you\s+)?(?:open|launch|start)\s+(chrome|google chrome)\s+(?:and\s+then|then|and)\s+search(?:\s+for)?\s+(.+?)\s*[?.!]*$",
        normalized,
        re.I,
    )
    if browser_search:
        query = _clean_entity(browser_search.group(2))
        if not query or len(query) > 300:
            return {"unsupported": "The browser search text is empty or too long. No application was opened."}
        return {"actions": [
            _action("OPEN_APPLICATION", application="Google Chrome"),
            _action("FOCUS_APPLICATION", application="Google Chrome"),
            _action("PRESS_KEY", key="CTRL_L"),
            _action("TYPE_TEXT", text=query),
            _action("PRESS_KEY", key="ENTER"),
        ]}

    chain = re.match(r"^(.+?)\s+(?:and\s+then|then|and)\s+(?:write|type)\s+(.+)$", normalized, re.I)
    if chain:
        before, text = chain.group(1).strip(), _clean_entity(chain.group(2))
        if text:
            open_match = re.match(r"^(?:please\s+)?(?:could you\s+|can you\s+)?(?:open|launch|start)\s+(.+)$", before, re.I)
            opened = _open_action(open_match.group(1)) if open_match else None
            if not opened or opened.get("type") != "OPEN_APPLICATION":
                return {"unsupported": "This action chain requires one known application followed by explicit text. No action was run."}
            return {"actions": [
                opened,
                _action("FOCUS_APPLICATION", application=opened["application"]),
                _action("TYPE_TEXT", text=text),
            ]}

    if re.match(r"^(?:please\s+)?(?:(?:could|can)\s+you\s+)?(?:open|launch|start)\s+.+\s+(?:and\s+then|then|and)\s+", normalized, re.I):
        return {"unsupported": "That action chain is not in CLIRO’s fixed action allowlist. No partial action was run."}

    open_match = re.match(r"^(?:please\s+)?(?:(?:could|can)\s+you\s+)?(?:open|launch|start|go to)\s+(.+?)\s*[?.!]*$", normalized, re.I)
    if open_match:
        opened = _open_action(open_match.group(1))
        return {"actions": [opened]} if opened else None

    explicit_type_match = re.match(
        r"^(?:please\s+)?(?:type(?:\s+the\s+following(?:\s+text)?|\s+this)?\s*[:,-]?\s*|write\s+(?:the\s+following\s+text|this\s+text|this)\s*[:,-]\s*)(.+?)\s*[?.!]*$",
        normalized,
        re.I,
    )
    if explicit_type_match:
        text = _clean_entity(explicit_type_match.group(1))
        if not text or re.match(r"^(?:my name|this|the following text)$", text, re.I):
            return {"unsupported": "Please include the exact text CLIRO should type; it will not invent or infer text."}
        return {"actions": [_action("TYPE_TEXT", text=text)]}

    return None


def authorize_computer_action_plan(
    plan: dict[str, Any],
    approval_granted: bool,
    permission_engine: PermissionEngine,
) -> bool:
    actions = plan.get("actions")
    if not isinstance(actions, list) or not actions or len(actions) > 8:
        return False
    for action in actions:
        if not isinstance(action, dict) or not isinstance(action.get("type"), str):
            return False
        level_name = action["type"]
        level = required_permission(level_name, action.get("key"))
        authorized = permission_engine.check_permission(ToolAction(
            name=f"computer.{level_name}",
            level=level,
            description=f"Perform the explicit {level_name} step in the local computer action plan",
            approval_granted=approval_granted,
        ))
        if not authorized:
            return False
    return True
