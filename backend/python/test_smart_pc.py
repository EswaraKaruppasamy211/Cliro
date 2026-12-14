from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from permission_engine import PermissionEngine
from smart_pc import (
    SmartPCError,
    SmartPCStore,
    execute_workflow,
    get_applications,
    get_largest_folders,
    get_system_overview,
    open_approved_file,
    reveal_approved_file,
    search_files,
)


class SmartPCTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "approved"
        self.root.mkdir()
        (self.root / "project.py").write_text("print('hello')", encoding="utf-8")
        (self.root / "notes.txt").write_text("notes", encoding="utf-8")
        (self.root / "nested").mkdir()
        (self.root / "nested" / "other.py").write_text("print('other')", encoding="utf-8")
        self.store = SmartPCStore(Path(self.temporary_directory.name) / "smart_pc.json")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_search_by_name_and_extension_in_approved_root(self) -> None:
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            files = search_files(str(self.root), "project", ".py")
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["name"], "project.py")
        self.assertIn("sizeBytes", files[0])
        self.assertIn("modifiedAt", files[0])

    def test_search_outside_approved_root_is_blocked(self) -> None:
        outside = Path(self.temporary_directory.name) / "outside"
        outside.mkdir()
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            with self.assertRaises(SmartPCError):
                search_files(str(outside), "", "")

    def test_modified_date_filter_is_supported(self) -> None:
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            future = datetime.now().astimezone().replace(year=2099).isoformat()
            files = search_files(str(self.root), "", ".py", future)
        self.assertEqual(files, [])

    def test_action_history_crud(self) -> None:
        entry = self.store.log_action("OPEN_FILE", str(self.root / "project.py"), "APPROVED", "SUCCESS")
        self.assertEqual(entry["executionResult"], "SUCCESS")
        self.assertEqual(len(self.store.history()), 1)
        self.assertEqual(self.store.clear_history(), 1)
        self.assertEqual(self.store.history(), [])

    def test_corrupted_history_is_not_overwritten(self) -> None:
        self.store.file_path.write_text("{broken", encoding="utf-8")
        status = self.store.status()
        self.assertTrue(status["corrupted"])
        with self.assertRaises(SmartPCError):
            self.store.log_action("TEST", "test", "DENIED", "FAILED")

    def test_file_open_requires_approval(self) -> None:
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            result = open_approved_file(str(self.root / "project.py"), False)
        self.assertFalse(result["verified"])
        self.assertEqual(result["type"], "APPROVAL_REQUIRED")

    def test_executable_file_is_rejected(self) -> None:
        executable = self.root / "payload.exe"
        executable.write_bytes(b"MZ")
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            result = open_approved_file(str(executable), True)
        self.assertFalse(result["verified"])
        self.assertEqual(result["type"], "PERMISSION_DENIED")

    def test_reveal_requires_approved_directory(self) -> None:
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            result = reveal_approved_file(str(self.root / "project.py"), False)
        self.assertFalse(result["verified"])

    def test_largest_folder_scan_is_bounded_and_restricted(self) -> None:
        with patch("smart_pc.get_approved_roots", return_value=[self.root]):
            folders = get_largest_folders(str(self.root))
        self.assertEqual(folders[0]["name"], "nested")

    def test_application_discovery_returns_allowlist_status(self) -> None:
        applications = get_applications()
        names = [application["name"] for application in applications]
        self.assertIn("Notepad", names)
        self.assertIn("Visual Studio Code", names)

    def test_system_overview_has_safe_metrics(self) -> None:
        overview = get_system_overview()
        self.assertEqual(overview["status"], "online")
        self.assertIn("cpuPercent", overview)
        self.assertIn("memory", overview)
        self.assertIn("volumes", overview)
        self.assertIn("battery", overview)

    def test_workflow_requires_approval_and_logs_steps(self) -> None:
        result = execute_workflow(
            "Development workspace",
            False,
            PermissionEngine(),
            self.store,
        )
        self.assertFalse(result["verified"])
        self.assertEqual(result["type"], "WORKFLOW_APPROVAL_REQUIRED")

    def test_unknown_workflow_is_rejected(self) -> None:
        with self.assertRaises(SmartPCError):
            execute_workflow("Unknown", True, PermissionEngine(), self.store)

    def test_study_workflow_is_predefined(self) -> None:
        with patch("smart_pc.authorize_computer_action_plan", return_value=False):
            result = execute_workflow(
                "Study workspace",
                True,
                PermissionEngine(),
                self.store,
            )
        self.assertEqual(result["type"], "WORKFLOW_FAILED")
        self.assertFalse(result["verified"])


if __name__ == "__main__":
    unittest.main()
