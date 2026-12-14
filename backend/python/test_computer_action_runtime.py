from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from computer_action_runtime import _resolve_folder, execute_computer_action_plan


class ComputerActionRuntimeTests(unittest.TestCase):
    def test_application_launch_uses_only_resolved_allowlisted_executable(self) -> None:
        process = Mock()
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch(
                "computer_action_runtime._find_application_executable",
                return_value=Path(r"C:\Windows\System32\notepad.exe"),
            ),
            patch("computer_action_runtime.subprocess.Popen", return_value=process) as popen,
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "OPEN_APPLICATION", "application": "Notepad"}],
            })

        self.assertEqual(result["type"], "APPLICATION_OPENED")
        self.assertTrue(result["verified"])
        popen.assert_called_once_with(
            [r"C:\Windows\System32\notepad.exe"],
            shell=False,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def test_antigravity_launch_uses_its_fixed_windows_install_paths(self) -> None:
        process = Mock()
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch.dict("computer_action_runtime.os.environ", {
                "LOCALAPPDATA": r"C:\Users\tester\AppData\Local",
            }),
            patch("computer_action_runtime.Path.is_file", return_value=True),
            patch("computer_action_runtime.subprocess.Popen", return_value=process) as popen,
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "OPEN_APPLICATION", "application": "Antigravity"}],
            })

        self.assertEqual(result["type"], "APPLICATION_OPENED")
        self.assertTrue(result["verified"])
        self.assertEqual(
            popen.call_args.args[0],
            [r"C:\Users\tester\AppData\Local\Programs\Antigravity\Antigravity.exe"],
        )

    def test_multi_step_plan_is_rejected_before_any_application_launch(self) -> None:
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.subprocess.Popen") as popen,
        ):
            result = execute_computer_action_plan({
                "actions": [
                    {"type": "OPEN_APPLICATION", "application": "Notepad"},
                    {"type": "TYPE_TEXT", "text": "unsafe target"},
                ],
            })

        self.assertEqual(result["type"], "ACTION_UNAVAILABLE")
        self.assertIn("No action was taken", result["message"])
        popen.assert_not_called()

    def test_unknown_application_cannot_select_an_executable(self) -> None:
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.subprocess.Popen") as popen,
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "OPEN_APPLICATION", "application": "PowerShell"}],
            })

        self.assertEqual(result["type"], "APPLICATION_NOT_FOUND")
        popen.assert_not_called()

    def test_folder_open_requires_existing_explicit_path(self) -> None:
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime._resolve_folder", return_value=None),
            patch("computer_action_runtime.os.startfile") as startfile,
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "OPEN_FOLDER", "folder": r"C:\missing"}],
            })

        self.assertEqual(result["type"], "FOLDER_NOT_FOUND")
        startfile.assert_not_called()

    def test_cliro_folder_alias_uses_the_configured_project_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project_root = Path(temporary)
            with patch("computer_action_runtime.get_projects_root", return_value=project_root):
                self.assertEqual(_resolve_folder("CLIRO"), project_root)

    def test_volume_keypress_uses_allowlisted_windows_virtual_key(self) -> None:
        user32 = Mock()
        windll = Mock(user32=user32)
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.ctypes.windll", windll, create=True),
            patch("computer_action_runtime.time.sleep"),
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "PRESS_KEY", "key": "VOLUME_UP"}],
            })

        self.assertEqual(result["type"], "ACTION_SUCCESS")
        self.assertTrue(result["verified"])
        self.assertEqual(user32.keybd_event.call_args_list[0].args, (0xAF, 0, 0, 0))
        self.assertEqual(user32.keybd_event.call_args_list[1].args, (0xAF, 0, 0x0002, 0))

    def test_minimize_windows_targets_visible_windows_and_verifies_action(self) -> None:
        user32 = Mock()
        user32.IsWindowVisible.return_value = True
        user32.GetWindow.return_value = 0

        def enumerate_windows(callback, parameter):
            callback(101, parameter)
            return True

        user32.EnumWindows.side_effect = enumerate_windows
        windll = Mock(user32=user32)
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.ctypes.windll", windll, create=True),
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "MINIMIZE_ALL_WINDOWS"}],
            })

        self.assertEqual(result["type"], "ACTION_SUCCESS")
        self.assertTrue(result["verified"])
        user32.ShowWindow.assert_called_once_with(101, 6)

    def test_lock_action_calls_the_windows_lock_api(self) -> None:
        user32 = Mock()
        user32.LockWorkStation.return_value = True
        windll = Mock(user32=user32)
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.ctypes.windll", windll, create=True),
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "LOCK_WORKSTATION"}],
            })

        self.assertEqual(result["type"], "ACTION_SUCCESS")
        self.assertTrue(result["verified"])
        user32.LockWorkStation.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
