from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from personal_manager import PersonalManagerError, PersonalManagerStore


class PersonalManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.store = PersonalManagerStore(Path(self.temporary_directory.name) / "manager.json")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_task_crud_and_completion(self) -> None:
        task = self.store.create_task("Finish project", "Build the report", "high")
        self.assertEqual(task["status"], "pending")
        updated = self.store.update_task(task["id"], {"status": "completed", "priority": "low"})
        self.assertEqual(updated["status"], "completed")
        self.assertEqual(updated["priority"], "low")
        self.assertTrue(self.store.delete_task(task["id"]))

    def test_task_filters_and_due_dates(self) -> None:
        due = (datetime.now().astimezone() - timedelta(days=1)).isoformat()
        self.store.create_task("Overdue item", "", "high", due)
        self.store.create_task("Future item", "", "low", None)
        status = self.store.status()
        self.assertEqual(status["tasks"]["pending"], 2)
        self.assertEqual(status["tasks"]["overdue"], 1)
        self.assertEqual(len(self.store.list_tasks(status="pending", priority="high")), 1)

    def test_invalid_task_input(self) -> None:
        with self.assertRaises(PersonalManagerError):
            self.store.create_task("", "")
        with self.assertRaises(PersonalManagerError):
            self.store.create_task("Valid", "", "urgent")

    def test_reminder_crud_and_due_detection(self) -> None:
        past = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat()
        reminder = self.store.create_reminder("Study", past, "Math")
        due = self.store.due_reminders()
        self.assertEqual(len(due), 1)
        acknowledged = self.store.acknowledge_due_reminders()
        self.assertEqual(len(acknowledged), 1)
        self.assertEqual(self.store.due_reminders(), [])
        self.store.update_reminder(reminder["id"], {"status": "completed"})
        self.assertTrue(self.store.delete_reminder(reminder["id"]))

    def test_duplicate_notification_prevention(self) -> None:
        past = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat()
        self.store.create_reminder("Study", past)
        first = self.store.acknowledge_due_reminders()
        second = self.store.acknowledge_due_reminders()
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_future_reminder_is_not_due(self) -> None:
        future = (datetime.now().astimezone() + timedelta(hours=2)).isoformat()
        self.store.create_reminder("Later", future)
        self.assertEqual(self.store.due_reminders(), [])

    def test_invalid_reminder_time(self) -> None:
        with self.assertRaises(PersonalManagerError):
            self.store.create_reminder("Study", "not-a-date")

    def test_timezone_offsets_are_normalized_for_comparison(self) -> None:
        now = datetime.now().astimezone()
        reminder = self.store.create_reminder("Offset reminder", (now - timedelta(minutes=5)).isoformat())
        due_at = datetime.fromisoformat(reminder["remindAt"])
        self.assertIsNotNone(due_at.tzinfo)
        self.assertEqual(len(self.store.due_reminders()), 1)

    def test_study_session_crud(self) -> None:
        session = self.store.create_study_session(
            "Mathematics",
            "Calculus",
            "2026-12-15",
            "18:30",
            90,
        )
        self.assertEqual(session["plannedDate"], "2026-12-15")
        updated = self.store.update_study_session(session["id"], {"status": "completed"})
        self.assertEqual(updated["status"], "completed")
        self.assertTrue(self.store.delete_study_session(session["id"]))

    def test_invalid_study_session_input(self) -> None:
        with self.assertRaises(PersonalManagerError):
            self.store.create_study_session("Math", "Calculus", "2026-12-15", "25:99", 60)
        with self.assertRaises(PersonalManagerError):
            self.store.create_study_session("Math", "Calculus", "2026-12-15", "18:30", 0)

    def test_corrupted_storage_is_not_overwritten(self) -> None:
        file_path = Path(self.store.file_path)
        file_path.write_text("{broken", encoding="utf-8")
        status = self.store.status()
        self.assertTrue(status["corrupted"])
        with self.assertRaises(PersonalManagerError):
            self.store.create_task("Safe task")
        self.assertEqual(file_path.read_text(encoding="utf-8"), "{broken")

    def test_persistent_storage_round_trip(self) -> None:
        self.store.create_task("Persistent task")
        reloaded = PersonalManagerStore(self.store.file_path)
        self.assertEqual(reloaded.list_tasks()[0]["title"], "Persistent task")

    def test_progress_summary(self) -> None:
        one = self.store.create_task("One")
        self.store.create_task("Two")
        self.store.update_task(one["id"], {"status": "completed"})
        status = self.store.status()
        self.assertEqual(status["progressPercent"], 50.0)

    def test_atomic_save_writes_valid_json(self) -> None:
        self.store.create_reminder("Reminder", (datetime.now().astimezone() + timedelta(hours=1)).isoformat())
        document = json.loads(self.store.file_path.read_text(encoding="utf-8"))
        self.assertEqual(document["version"], 1)
        self.assertEqual(len(document["reminders"]), 1)
        self.assertFalse(self.store.file_path.with_suffix(".tmp").exists())


if __name__ == "__main__":
    unittest.main()
