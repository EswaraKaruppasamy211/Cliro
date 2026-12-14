from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import time
from typing import Any

from project_workspace import get_projects_root


_APP_EXECUTABLES = {
    "Notepad": "notepad.exe",
    "Calculator": "calc.exe",
    "Paint": "mspaint.exe",
    "Task Manager": "taskmgr.exe",
}
_APP_SYSTEM_PATHS = {
    "File Explorer": "explorer.exe",
}
_APP_URIS = {
    "Settings": "ms-settings:",
}
_APP_CANDIDATES = {
    "Google Chrome": (
        ("PROGRAMFILES", r"Google\Chrome\Application\chrome.exe"),
        ("PROGRAMFILES(X86)", r"Google\Chrome\Application\chrome.exe"),
        ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"),
    ),
    "Microsoft Edge": (
        ("PROGRAMFILES(X86)", r"Microsoft\Edge\Application\msedge.exe"),
        ("PROGRAMFILES", r"Microsoft\Edge\Application\msedge.exe"),
    ),
    "Visual Studio Code": (
        ("LOCALAPPDATA", r"Programs\Microsoft VS Code\Code.exe"),
        ("PROGRAMFILES", r"Microsoft VS Code\Code.exe"),
        ("PROGRAMFILES(X86)", r"Microsoft VS Code\Code.exe"),
    ),
    "Antigravity": (
        ("LOCALAPPDATA", r"Programs\Antigravity\Antigravity.exe"),
        ("PROGRAMFILES", r"Antigravity\Antigravity.exe"),
        ("PROGRAMFILES(X86)", r"Antigravity\Antigravity.exe"),
    ),
}
_APP_WINDOW_TOKENS = {
    "Notepad": ("notepad",),
    "Calculator": ("calculator",),
    "Paint": ("paint",),
    "Task Manager": ("task manager",),
    "File Explorer": ("file explorer", "explorer"),
    "Google Chrome": ("google chrome", "chrome"),
    "Microsoft Edge": ("microsoft edge", "edge"),
    "Visual Studio Code": ("visual studio code",),
    "Antigravity": ("antigravity",),
    "Settings": ("settings",),
}
_FOLDER_NAMES = {
    "Desktop": "Desktop",
    "Documents": "Documents",
    "Downloads": "Downloads",
    "Pictures": "Pictures",
    "Music": "Music",
    "Videos": "Videos",
}

_VK_CODES: dict[str, tuple[int, ...]] = {
    "ENTER": (0x0D,),
    "ESCAPE": (0x1B,),
    "TAB": (0x09,),
    "BACKSPACE": (0x08,),
    "WINDOWS": (0x5B,),
    "CTRL_C": (0x11, 0x43),
    "CTRL_V": (0x11, 0x56),
    "CTRL_A": (0x11, 0x41),
    "CTRL_L": (0x11, 0x4C),
    "ALT_TAB": (0x12, 0x09),
    "VOLUME_DOWN": (0xAE,),
    "VOLUME_UP": (0xAF,),
}


def _failure(message: str, action_type: str = "ACTION_UNAVAILABLE") -> dict[str, Any]:
    return {"type": action_type, "verified": False, "message": message}


def _find_application_executable(application: str) -> Path | None:
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    if application in _APP_SYSTEM_PATHS:
        executable = system_root / _APP_SYSTEM_PATHS[application]
        return executable if executable.is_file() else None
    if application in _APP_EXECUTABLES:
        executable = system_root / "System32" / _APP_EXECUTABLES[application]
        return executable if executable.is_file() else None
    for environment_name, relative_path in _APP_CANDIDATES.get(application, ()):
        base = os.environ.get(environment_name, "")
        if not base:
            continue
        executable = Path(base) / relative_path
        if executable.is_file():
            return executable
    return None


def _launch_application(application: object) -> dict[str, Any]:
    if not isinstance(application, str):
        return _failure("The requested application is not in CLIRO's safe launch allowlist.", "APPLICATION_NOT_FOUND")
    if os.name != "nt":
        return _failure("Application launch is currently supported only on Windows.")

    if application in _APP_URIS:
        try:
            os.startfile(_APP_URIS[application])
        except OSError as error:
            return _failure(f"Windows could not launch {application}: {error}", "APPLICATION_FAILED")
        return {
            "type": "APPLICATION_OPENED",
            "verified": True,
            "message": f"Launched {application}.",
        }

    executable = _find_application_executable(application)
    if executable is None:
        return _failure(f"{application} is not installed in a supported location.", "APPLICATION_NOT_FOUND")
    try:
        process = subprocess.Popen(
            [str(executable)],
            shell=False,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        return _failure(f"Windows could not launch {application}: {error}", "APPLICATION_FAILED")
    del process
    return {
        "type": "APPLICATION_OPENED",
        "verified": True,
        "message": f"Launched {application}.",
    }


def _resolve_folder(folder: object) -> Path | None:
    if not isinstance(folder, str) or not folder.strip():
        return None
    cleaned = folder.strip()
    home = Path.home()
    known_name = _FOLDER_NAMES.get(cleaned)
    if known_name:
        candidate = home / known_name
        if candidate.is_dir():
            return candidate
        environment = os.environ.get(f"USERPROFILE_{known_name.upper()}")
        if environment and Path(environment).is_dir():
            return Path(environment)
        return None
    if cleaned.lower() in {"cliro", "projects"}:
        root = get_projects_root()
        return root if root.is_dir() else None
    if not (len(cleaned) >= 3 and cleaned[1:3] == ":\\" and cleaned[0].isalpha()):
        return None
    candidate = Path(cleaned)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    if resolved.is_dir():
        return resolved
    return None


def _open_folder(folder: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Folder opening is currently supported only on Windows.")
    path = _resolve_folder(folder)
    if path is None:
        return _failure("That folder does not exist or is outside the safe folder allowlist.", "FOLDER_NOT_FOUND")
    try:
        os.startfile(str(path))
    except OSError as error:
        return _failure(f"Windows could not open that folder: {error}", "ACTION_FAILED")
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Opened {path} in File Explorer.",
    }


def open_project_in_vscode(folder: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Opening a project in VS Code is currently supported only on Windows.")
    path = _resolve_folder(folder)
    if path is None:
        return _failure("The requested project folder does not exist.", "FOLDER_NOT_FOUND")
    root = get_projects_root().resolve()
    if root not in path.parents:
        return _failure("VS Code can only open a project inside the configured CLIRO workspace.", "PERMISSION_DENIED")
    executable = _find_application_executable("Visual Studio Code")
    if executable is None:
        return _failure("Visual Studio Code is not installed in a supported location.", "APPLICATION_NOT_FOUND")
    try:
        process = subprocess.Popen(
            [str(executable), str(path)],
            shell=False,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        return _failure(f"Windows could not open the project in VS Code: {error}", "APPLICATION_FAILED")
    del process
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Opened {path} in Visual Studio Code.",
    }


def _find_matching_windows(application: str) -> list[tuple[int, str]]:
    tokens = _APP_WINDOW_TOKENS.get(application)
    if not tokens or os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    matches: list[tuple[int, str]] = []
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value
        lowered = title.lower()
        if any(token in lowered for token in tokens):
            matches.append((hwnd, title))
        return True

    user32.EnumWindows(enum_proc_type(callback), 0)
    return matches


def _focus_application(application: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Window focus is currently supported only on Windows.")
    if not isinstance(application, str) or application not in _APP_WINDOW_TOKENS:
        return _failure("That application is not in CLIRO's window focus allowlist.")
    windows = _find_matching_windows(application)
    if not windows:
        return _failure(f"No open window was found for {application}.", "ACTION_FAILED")
    hwnd, title = windows[0]
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Focused {application} ({title}).",
    }


def _close_application(application: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Closing windows is currently supported only on Windows.")
    if not isinstance(application, str) or application not in _APP_WINDOW_TOKENS:
        return _failure("That application is not in CLIRO's graceful window-close allowlist.")
    windows = _find_matching_windows(application)
    if not windows:
        return _failure(f"No open {application} window was found to close.", "ACTION_FAILED")
    user32 = ctypes.windll.user32
    for hwnd, _ in windows[:3]:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Sent graceful close request to {application}.",
    }


def _close_foreground_window() -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Closing windows is currently supported only on Windows.")
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return _failure("No active foreground window was found.", "ACTION_FAILED")
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": "Sent graceful close request to the active foreground window.",
    }


def _minimize_all_windows() -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Window minimization is currently supported only on Windows.")

    user32 = ctypes.windll.user32
    windows: list[int] = []
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            windows.append(hwnd)
        return True

    user32.EnumWindows(enum_proc_type(callback), 0)
    if not windows:
        return _failure("No visible application windows were found to minimize.", "ACTION_FAILED")
    for hwnd in windows:
        user32.ShowWindow(hwnd, 6)
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Minimized {len(windows)} visible application window(s).",
    }


def _lock_workstation() -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Workstation locking is currently supported only on Windows.")
    if not ctypes.windll.user32.LockWorkStation():
        return _failure("Windows could not lock the workstation.", "ACTION_FAILED")
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": "Windows locked the workstation.",
    }


def _press_key(key: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Keyboard input is currently supported only on Windows.")
    if not isinstance(key, str) or key not in _VK_CODES:
        return _failure("That key is not in CLIRO's safe key allowlist.")
    user32 = ctypes.windll.user32
    vk_sequence = _VK_CODES[key]
    for vk in vk_sequence:
        user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    for vk in reversed(vk_sequence):
        user32.keybd_event(vk, 0, 0x0002, 0)  # KEYEVENTF_KEYUP
    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Sent safe key combination {key}.",
    }


def _type_text(text: object) -> dict[str, Any]:
    if os.name != "nt":
        return _failure("Text entry is currently supported only on Windows.")
    if not isinstance(text, str) or not text:
        return _failure("No text was provided to type.")
    if len(text) > 500:
        return _failure("Text entry is limited to 500 characters per command.")

    user32 = ctypes.windll.user32
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

    for ch in text:
        code = ord(ch)
        down = INPUT(type=1, union=_INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, None)))
        up = INPUT(type=1, union=_INPUT_UNION(ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)))
        user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
        user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))

    return {
        "type": "ACTION_SUCCESS",
        "verified": True,
        "message": f"Typed {len(text)} character(s) into the active window.",
    }


def execute_computer_action_plan(plan: dict[str, Any]) -> dict[str, Any]:
    actions = plan.get("actions")
    if not isinstance(actions, list) or len(actions) != 1 or not isinstance(actions[0], dict):
        return _failure(
            "This multi-step action cannot be safely completed because input and focus targets are not verified. No action was taken."
        )

    action = actions[0]
    action_type = action.get("type")
    if action_type == "OPEN_APPLICATION":
        return _launch_application(action.get("application"))
    if action_type == "OPEN_FOLDER":
        return _open_folder(action.get("folder"))
    if action_type == "FOCUS_APPLICATION":
        return _focus_application(action.get("application"))
    if action_type == "CLOSE_APPLICATION":
        return _close_application(action.get("application"))
    if action_type == "CLOSE_FOREGROUND_WINDOW":
        return _close_foreground_window()
    if action_type == "MINIMIZE_ALL_WINDOWS":
        return _minimize_all_windows()
    if action_type == "LOCK_WORKSTATION":
        return _lock_workstation()
    if action_type == "PRESS_KEY":
        return _press_key(action.get("key"))
    if action_type == "TYPE_TEXT":
        return _type_text(action.get("text"))
    return _failure(
        "This action needs a verified target or additional approval that is not available. No action was taken."
    )
