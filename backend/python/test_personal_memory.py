from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from personal_memory import (
    MemoryError,
    PersonalMemoryStore,
    retrieve_memory_context,
)


class PersonalMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.file_path = Path(self.temporary_directory.name) / "memory.json"
        self.store = PersonalMemoryStore(self.file_path)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_memory_is_disabled_by_default(self) -> None:
        status = self.store.status()
        self.assertFalse(status["enabled"])
        self.assertFalse(status["cloudSharing"])
        self.assertEqual(status["count"], 0)

    def test_enable_disable_and_save_list_update_delete(self) -> None:
        self.store.set_status(enabled=True)
        memory = self.store.save_memory(
            "project_context",
            "CLIRO stack",
            "CLIRO uses React and Python.",
        )
        self.assertEqual(len(self.store.list_memories()), 1)
        updated = self.store.update_memory(
            memory["id"],
            None,
            "CLIRO architecture",
            None,
        )
        self.assertEqual(updated["title"], "CLIRO architecture")
        self.assertTrue(self.store.delete_memory(memory["id"]))
        self.assertEqual(self.store.list_memories(), [])
        self.store.set_status(enabled=False)
        self.assertFalse(self.store.status()["enabled"])

    def test_save_requires_memory_enabled(self) -> None:
        with self.assertRaises(MemoryError):
            self.store.save_memory("general_context", "Preference", "Prefers concise answers.")

    def test_invalid_memory_input_is_rejected(self) -> None:
        self.store.set_status(enabled=True)
        with self.assertRaises(MemoryError):
            self.store.save_memory("unknown", "Title", "Content")
        with self.assertRaises(MemoryError):
            self.store.save_memory("general_context", "", "")

    def test_sensitive_information_is_rejected(self) -> None:
        self.store.set_status(enabled=True)
        with self.assertRaises(MemoryError):
            self.store.save_memory(
                "general_context",
                "Login",
                "My password is example-password",
            )

    def test_corrupted_storage_recovers_gracefully(self) -> None:
        self.file_path.write_text("{not-valid-json", encoding="utf-8")
        status = self.store.status()
        self.assertFalse(status["enabled"])
        self.assertIn("corrupted", status["warning"].lower())
        self.assertEqual(self.store.list_memories(), [])

    def test_clear_removes_all_and_disables_cloud_sharing(self) -> None:
        self.store.set_status(enabled=True, cloud_sharing=True)
        self.store.save_memory("general_context", "Work", "Working on CLIRO.")
        self.assertEqual(self.store.clear(), 1)
        status = self.store.status()
        self.assertFalse(status["cloudSharing"])
        self.assertEqual(status["count"], 0)

    def test_bounded_project_memory_retrieval(self) -> None:
        self.store.set_status(enabled=True)
        self.store.save_memory(
            "project_context",
            "CLIRO project",
            "Uses React and Python.",
        )
        self.store.save_memory(
            "general_context",
            "Food preference",
            "Prefers vegetarian meals.",
        )
        context = retrieve_memory_context(
            self.store,
            "How is the CLIRO project structured?",
            "OLLAMA",
        )
        self.assertIn("CLIRO project", context)
        self.assertNotIn("vegetarian", context)

    def test_memory_disabled_has_no_retrieval(self) -> None:
        context = retrieve_memory_context(
            self.store,
            "CLIRO project",
            "OLLAMA",
        )
        self.assertEqual(context, "")

    def test_openai_cloud_sharing_is_restricted(self) -> None:
        self.store.set_status(enabled=True)
        self.store.save_memory(
            "general_context",
            "Response preference",
            "Prefers concise answers.",
        )
        self.assertEqual(
            retrieve_memory_context(self.store, "Prefer a concise answer", "OPENAI"),
            "",
        )
        self.store.set_status(cloud_sharing=True)
        context = retrieve_memory_context(
            self.store,
            "Prefer a concise answer",
            "OPENAI",
        )
        self.assertIn("Response preference", context)

    def test_atomic_save_writes_valid_json(self) -> None:
        self.store.set_status(enabled=True)
        self.store.save_memory("user_preference", "Language", "Prefers Tamil.")
        document = json.loads(self.file_path.read_text(encoding="utf-8"))
        self.assertTrue(document["enabled"])
        self.assertEqual(document["memories"][0]["category"], "user_preference")
        self.assertFalse(self.file_path.with_suffix(".tmp").exists())


if __name__ == "__main__":
    unittest.main()
