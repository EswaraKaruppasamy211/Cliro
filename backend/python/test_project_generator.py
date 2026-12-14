from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from ai_providers import AIProviderError
from project_generator import ProjectGenerationError, generate_and_create_project
import project_workspace


_STUDENT_FILES = {
    "main.py": (
        "import argparse\n"
        "from database import StudentDatabase\n\n"
        "def main():\n"
        "    parser = argparse.ArgumentParser(description='Manage student records')\n"
        "    parser.add_argument('--database', default='students.db')\n"
        "    args = parser.parse_args()\n"
        "    with StudentDatabase(args.database) as database:\n"
        "        print(f'Student records available: {len(database.list_students())}')\n\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    ),
    "student.py": (
        "from dataclasses import dataclass\n\n"
        "@dataclass(frozen=True)\n"
        "class Student:\n"
        "    student_id: int\n"
        "    name: str\n"
        "    email: str\n"
        "    course: str\n"
    ),
    "database.py": (
        "import sqlite3\n"
        "from student import Student\n\n"
        "class StudentDatabase:\n"
        "    def __init__(self, path):\n"
        "        self.connection = sqlite3.connect(path)\n"
        "        self.connection.execute('CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, course TEXT NOT NULL)')\n"
        "        self.connection.commit()\n\n"
        "    def add_student(self, name, email, course):\n"
        "        cursor = self.connection.execute('INSERT INTO students (name, email, course) VALUES (?, ?, ?)', (name, email, course))\n"
        "        self.connection.commit()\n"
        "        return cursor.lastrowid\n\n"
        "    def list_students(self):\n"
        "        rows = self.connection.execute('SELECT id, name, email, course FROM students ORDER BY name').fetchall()\n"
        "        return [Student(*row) for row in rows]\n\n"
        "    def update_student(self, student_id, name, email, course):\n"
        "        cursor = self.connection.execute('UPDATE students SET name=?, email=?, course=? WHERE id=?', (name, email, course, student_id))\n"
        "        self.connection.commit()\n"
        "        return cursor.rowcount == 1\n\n"
        "    def delete_student(self, student_id):\n"
        "        cursor = self.connection.execute('DELETE FROM students WHERE id=?', (student_id,))\n"
        "        self.connection.commit()\n"
        "        return cursor.rowcount == 1\n\n"
        "    def close(self):\n"
        "        self.connection.close()\n\n"
        "    def __enter__(self):\n"
        "        return self\n\n"
        "    def __exit__(self, exc_type, exc_value, traceback):\n"
        "        self.close()\n"
    ),
    "requirements.txt": "# Uses only the Python standard library.\n",
    "README.md": (
        "# Student Management System\n\n"
        "A local SQLite-backed student record manager with add, list, update, and delete operations.\n\n"
        "## Setup\n"
        "Use Python 3.11 or later. No third-party packages are required; requirements.txt documents this.\n\n"
        "## Run\n"
        "Run `python main.py` from this folder. Pass `--database students.db` to select the database file.\n"
    ),
}


class _FakeOllama:
    configured_model = "qwen3:4b"

    def __init__(self, plan: dict[str, object] | None = None, files: dict[str, str] | None = None) -> None:
        self.plan = plan or {
            "summary": "A modular SQLite-backed student record manager.",
            "architecture": ["Student data model", "SQLite CRUD repository", "Command-line entry point"],
            "directories": [],
            "files": [
                {"path": "main.py", "purpose": "Application entry point"},
                {"path": "student.py", "purpose": "Student record data model"},
                {"path": "database.py", "purpose": "SQLite create, read, update, and delete operations"},
            ],
            "dependencies": [],
            "runInstructions": ["python main.py"],
        }
        self.files = files or _STUDENT_FILES
        self.calls = 0

    def generate_json(self, prompt: str, response_schema: dict[str, object], model: str | None, num_predict: int) -> dict[str, object]:
        del response_schema, model, num_predict
        if self.calls == 0:
            self.calls += 1
            return self.plan
        self.calls += 1
        correction = re.search(r"File to regenerate: ([^\n]+)$", prompt)
        if correction:
            path = correction.group(1)
            return {"files": {path: self.files[path]}}
        match = re.search(r"Files to generate now:\n(\[.*?\])(?:\n\nQUALITY RETRY:|\Z)", prompt, re.DOTALL)
        if not match:
            raise AssertionError("Generation request did not identify its file batch.")
        files = json.loads(match.group(1))
        return {"files": {entry["path"]: self.files[entry["path"]] for entry in files}}


class _ImportCorrectingOllama(_FakeOllama):
    def generate_json(self, prompt: str, response_schema: dict[str, object], model: str | None, num_predict: int) -> dict[str, object]:
        if "File to regenerate: src/main.py" in prompt:
            return {
                "files": {
                    "src/main.py": (
                        "from src.student import Student\n\n"
                        "def main():\n"
                        "    student = Student('Ada Lovelace')\n"
                        "    print(student.name)\n"
                        "    return 0\n"
                    )
                }
            }
        return super().generate_json(prompt, response_schema, model, num_predict)


class _RetryingQualityOllama(_FakeOllama):
    def __init__(self, files: dict[str, str]) -> None:
        super().__init__(files=files)
        self.quality_attempts = 0

    def generate_json(self, prompt: str, response_schema: dict[str, object], model: str | None, num_predict: int) -> dict[str, object]:
        if "QUALITY RETRY:" not in prompt:
            return super().generate_json(prompt, response_schema, model, num_predict)
        self.quality_attempts += 1
        if self.quality_attempts == 1:
            return super().generate_json(prompt, response_schema, model, num_predict)
        match = re.search(r"Files to generate now:\n(\[.*?\])(?:\n\nQUALITY RETRY:|\Z)", prompt, re.DOTALL)
        if not match:
            raise AssertionError("Quality retry did not identify its file batch.")
        files = json.loads(match.group(1))
        returned = {entry["path"]: _STUDENT_FILES[entry["path"]] for entry in files}
        if "requirements.txt" in returned:
            returned["requirements.txt"] = "sqlite3\n"
        return {"files": returned}


class ProjectGeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "projects"
        self.registry = Path(self.temporary.name) / "registry.json"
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

    def test_generates_and_verifies_modular_student_management_project(self) -> None:
        progress: list[dict[str, object]] = []
        result = generate_and_create_project(
            _FakeOllama(),
            "Student Management System",
            "Student-Management-System",
            "Add, view, update, and delete student records using a local database.",
            "python",
            progress=progress.append,
        )
        project_path = Path(result["project"]["path"])
        self.assertEqual(project_path, self.root / "Student-Management-System")
        self.assertEqual(
            {path.name for path in project_path.iterdir()},
            {"main.py", "student.py", "database.py", "requirements.txt", "README.md"},
        )
        self.assertIn("add_student", (project_path / "database.py").read_text(encoding="utf-8"))
        self.assertIn("update_student", (project_path / "database.py").read_text(encoding="utf-8"))
        self.assertIn("delete_student", (project_path / "database.py").read_text(encoding="utf-8"))
        self.assertIn("python main.py", (project_path / "README.md").read_text(encoding="utf-8"))
        self.assertIn("standard library", (project_path / "requirements.txt").read_text(encoding="utf-8"))
        self.assertEqual(result["generation"]["status"], "COMPLETED")
        self.assertEqual(len(result["generation"]["filesPopulated"]), 5)
        self.assertTrue(all(entry["status"] == "POPULATED" for entry in result["generation"]["files"]))
        self.assertEqual(result["snapshot"]["fileCount"], 5)
        self.assertIn("PLANNING", [event["stage"] for event in progress])
        self.assertIn("WRITING_FILES", [event["stage"] for event in progress])

    def test_rejects_traversal_in_model_project_plan_before_writing(self) -> None:
        plan = {
            "summary": "Unsafe plan",
            "architecture": [],
            "directories": [],
            "files": [{"path": "../outside.py", "purpose": "escape"}],
            "dependencies": [],
            "runInstructions": ["python main.py"],
        }
        with self.assertRaisesRegex(ProjectGenerationError, "unsafe file path"):
            generate_and_create_project(
                _FakeOllama(plan=plan),
                "Unsafe Project",
                "unsafe-project",
                "A valid description.",
                "python",
            )
        self.assertFalse(self.root.exists())

    def test_ollama_failure_does_not_create_a_placeholder_project(self) -> None:
        provider = _FakeOllama()

        def fail(*_args: object, **_kwargs: object) -> dict[str, object]:
            raise AIProviderError("Ollama is offline")

        provider.generate_json = fail  # type: ignore[method-assign]
        with self.assertRaisesRegex(ProjectGenerationError, "Ollama is offline"):
            generate_and_create_project(
                provider,
                "Offline Project",
                "offline-project",
                "A real project.",
                "python",
            )
        self.assertFalse(self.root.exists())

    def test_rejects_python_syntax_errors_and_placeholder_source(self) -> None:
        files = dict(_STUDENT_FILES)
        files["main.py"] = "def broken(:\n"
        with self.assertRaisesRegex(ProjectGenerationError, "syntax error"):
            generate_and_create_project(
                _FakeOllama(files=files),
                "Broken Project",
                "broken-project",
                "A real project.",
                "python",
            )
        self.assertFalse(self.root.exists())
        files["main.py"] = "print('Project ready')\n" * 4
        with self.assertRaisesRegex(ProjectGenerationError, "placeholder"):
            generate_and_create_project(
                _FakeOllama(files=files),
                "Placeholder Project",
                "placeholder-project",
                "A real project.",
                "python",
            )
        self.assertFalse(self.root.exists())
        files["main.py"] = (
            "import sys\n\n"
            "if __name__ == '__main__':\n"
            "    print('This is a runnable entry point. Run the application using another file instead.')\n"
        )
        with self.assertRaisesRegex(ProjectGenerationError, "placeholder marker"):
            generate_and_create_project(
                _FakeOllama(files=files),
                "Instruction Only Project",
                "instruction-only-project",
                "A real project.",
                "python",
            )
        self.assertFalse(self.root.exists())

    def test_retries_quality_validation_before_rejecting_generation(self) -> None:
        files = dict(_STUDENT_FILES)
        files["main.py"] = "def broken(:\n"
        provider = _RetryingQualityOllama(files=files)
        result = generate_and_create_project(
            provider,
            "Retry Quality Project",
            "retry-quality-project",
            "A student management application.",
            "python",
        )
        self.assertEqual(provider.quality_attempts, 2)
        self.assertTrue((Path(result["project"]["path"]) / "main.py").is_file())

    def test_rejects_python_imports_that_do_not_resolve_to_files_or_dependencies(self) -> None:
        files = dict(_STUDENT_FILES)
        files["main.py"] = (
            "import missing_student_store\n\n"
            "def main():\n"
            "    print('Student records manager')\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        )
        with self.assertRaisesRegex(ProjectGenerationError, "neither a project module nor a declared dependency"):
            generate_and_create_project(
                _FakeOllama(files=files),
                "Unlinked Project",
                "unlinked-project",
                "A student management application.",
                "python",
            )
        self.assertFalse(self.root.exists())

    def test_rejects_undefined_python_names_before_creating_project(self) -> None:
        files = dict(_STUDENT_FILES)
        files["main.py"] = (
            "def main():\n"
            "    print(re.match('student', 'student'))\n\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        )
        with self.assertRaisesRegex(ProjectGenerationError, "undefined Python name.*re"):
            generate_and_create_project(
                _FakeOllama(files=files),
                "Undefined Name Project",
                "undefined-name-project",
                "A student management application.",
                "python",
            )
        self.assertFalse(self.root.exists())

    def test_removes_standard_library_modules_from_python_requirements(self) -> None:
        files = dict(_STUDENT_FILES)
        files["requirements.txt"] = "sqlite3\npython==3.7\nrequests>=2.0\n"
        result = generate_and_create_project(
            _FakeOllama(files=files),
            "Normalized Requirements Project",
            "normalized-requirements-project",
            "A student management application.",
            "python",
        )
        requirements = (Path(result["project"]["path"]) / "requirements.txt").read_text(encoding="utf-8")
        self.assertNotIn("sqlite3", requirements)
        self.assertNotIn("python==3.7", requirements)
        self.assertIn("requests>=2.0", requirements)

    def test_documents_standard_library_only_python_requirements(self) -> None:
        files = dict(_STUDENT_FILES)
        files["requirements.txt"] = "sqlite3\n"
        result = generate_and_create_project(
            _FakeOllama(files=files),
            "Standard Library Project",
            "standard-library-project",
            "A student management application.",
            "python",
        )
        requirements = (Path(result["project"]["path"]) / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("standard library", requirements)
        self.assertNotIn("sqlite3", requirements)

    def test_adds_python_setup_and_entry_point_instructions_to_readme(self) -> None:
        files = dict(_STUDENT_FILES)
        files["README.md"] = "# Student Management System\n\nA local student record manager.\n"
        result = generate_and_create_project(
            _FakeOllama(files=files),
            "README Normalization Project",
            "readme-normalization-project",
            "A student management application.",
            "python",
        )
        readme = (Path(result["project"]["path"]) / "README.md").read_text(encoding="utf-8")
        self.assertIn("python -m pip install -r requirements.txt", readme)
        self.assertIn("python main.py", readme)


    def test_corrects_unqualified_imports_for_nested_project_modules(self) -> None:
        plan = {
            "summary": "A modular student application.",
            "architecture": ["Student model", "CLI entry point"],
            "directories": ["src"],
            "files": [
                {"path": "main.py", "purpose": "Runnable entry point"},
                {"path": "src/main.py", "purpose": "Application logic"},
                {"path": "src/student.py", "purpose": "Student model"},
            ],
            "dependencies": [],
            "runInstructions": ["python main.py"],
        }
        files = {
            "main.py": (
                "from src import main\n\n"
                "if __name__ == '__main__':\n"
                "    raise SystemExit(main.main())\n"
            ),
            "src/main.py": (
                "from student import Student\n\n"
                "def main():\n"
                "    student = Student('Ada Lovelace')\n"
                "    print(student.name)\n"
                "    return 0\n"
            ),
            "src/student.py": (
                "class Student:\n"
                "    def __init__(self, name: str):\n"
                "        self.name = name\n"
            ),
            "requirements.txt": "# Uses only the Python standard library.\n",
            "README.md": (
                "# Student Application\n\n"
                "## Setup\nNo third-party packages are required.\n\n"
                "## Run\nRun `python main.py` from the project root.\n"
            ),
        }
        result = generate_and_create_project(
            _ImportCorrectingOllama(plan=plan, files=files),
            "Nested Import Project",
            "nested-import-project",
            "A small student application.",
            "python",
        )
        generated = Path(result["project"]["path"]) / "src" / "main.py"
        self.assertIn("from src.student import Student", generated.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
