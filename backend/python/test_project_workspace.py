from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import project_workspace


class ProjectWorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "projects"
        self.registry = Path(self.temporary.name) / "registry.json"
        self.registry.touch()
        self.registry.write_text('{"projects":[]}', encoding="utf-8")
        self.patches = [
            patch.object(project_workspace, "CLIRO_PROJECTS_ROOT", self.root),
            patch.object(project_workspace, "_registry_path", return_value=self.registry),
            patch.object(project_workspace, "_validate_projects_root"),
        ]
        for item in self.patches:
            item.start()

    def tearDown(self) -> None:
        for item in reversed(self.patches):
            item.stop()
        self.temporary.cleanup()

    def test_create_and_scan_project_return_bounded_snapshot(self) -> None:
        project = project_workspace.create_project("Sample Project", "python", confirmed=True)
        snapshot = project_workspace.open_registered_project(project["id"])
        self.assertEqual(snapshot["project"]["name"], "Sample Project")
        self.assertEqual(snapshot["fileCount"], 2)
        self.assertFalse(snapshot["bounded"])

    def test_inventory_and_assistant_context_exclude_sensitive_and_generated_files(self) -> None:
        project = project_workspace.create_project("Safe Project", "python", confirmed=True)
        root = Path(project["path"])
        (root / ".env").write_text("API_KEY=not-for-reading", encoding="utf-8")
        (root / "private_credentials.json").write_text("secret", encoding="utf-8")
        (root / "node_modules").mkdir()
        (root / "node_modules" / "hidden.py").write_text("private", encoding="utf-8")

        snapshot = project_workspace.open_registered_project(project["id"])
        _, context = project_workspace.assistant_context(project["id"], "Explain main.py")
        listed = {entry["path"] for entry in snapshot["files"]}
        self.assertIn("main.py", listed)
        self.assertNotIn(".env", listed)
        self.assertNotIn("private_credentials.json", listed)
        self.assertNotIn("node_modules/hidden.py", listed)
        self.assertIn("main.py", context)
        self.assertNotIn("not-for-reading", context)
        self.assertNotIn("private", context)

    def test_project_file_read_rejects_sensitive_files_and_traversal(self) -> None:
        project = project_workspace.create_project("Read Project", "python", confirmed=True)
        root = Path(project["path"])
        (root / ".env").write_text("SECRET=value", encoding="utf-8")

        with self.assertRaisesRegex(project_workspace.ProjectWorkspaceError, "sensitive"):
            project_workspace.read_project_file(project["id"], ".env")
        with self.assertRaisesRegex(project_workspace.ProjectWorkspaceError, "inside the project"):
            project_workspace.read_project_file(project["id"], "..\\outside.txt")

    def test_single_file_analysis_reports_python_syntax_errors(self) -> None:
        project = project_workspace.create_project("Analysis Project", "python", confirmed=True)
        root = Path(project["path"])
        (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")

        analysis = project_workspace.analyze_project_file(project["id"], "broken.py")
        self.assertEqual(analysis["filesScanned"], ["broken.py"])
        self.assertEqual(analysis["errors"][0]["type"], "PYTHON_SYNTAX")
        self.assertEqual(analysis["errors"][0]["line"], 1)

    def test_create_requires_explicit_confirmation(self) -> None:
        with self.assertRaisesRegex(project_workspace.ProjectWorkspaceError, "explicit confirmation"):
            project_workspace.create_project("No Approval", "blank", confirmed=False)

    def test_create_uses_folder_name_and_preserves_display_name(self) -> None:
        project = project_workspace.create_project(
            "Student Management System",
            "python",
            confirmed=True,
            folder_name="student-manager",
        )
        self.assertEqual(project["name"], "Student Management System")
        self.assertEqual(Path(project["path"]), self.root / "student-manager")

    def test_generated_paths_reject_traversal_and_case_insensitive_duplicates(self) -> None:
        for generated_files, error in (
            ({"../outside.py": "print('not allowed')"}, "safe project-relative"),
            ({"src/main.py": "print('one')", "src/MAIN.py": "print('two')"}, "duplicate"),
        ):
            with self.subTest(error=error):
                with self.assertRaisesRegex(project_workspace.ProjectWorkspaceError, error):
                    project_workspace.create_project(
                        "Unsafe Project",
                        "python",
                        confirmed=True,
                        custom_files=generated_files,
                    )
                self.assertFalse((self.root / "Unsafe Project").exists())


if __name__ == "__main__":
    unittest.main()
