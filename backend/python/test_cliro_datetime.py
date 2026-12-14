from datetime import datetime, timedelta, timezone
import unittest

from cliro_datetime import answer_local_datetime


class LocalDateTimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(
            2026,
            12,
            4,
            16,
            39,
            tzinfo=timezone(timedelta(hours=5, minutes=30), "IST"),
        )

    def test_answers_local_time_with_timezone(self) -> None:
        self.assertEqual(
            answer_local_datetime("What time is it?", self.now),
            "It is 4:39 PM (IST, UTC+05:30).",
        )

    def test_answers_local_date(self) -> None:
        self.assertEqual(
            answer_local_datetime("What is today's date?", self.now),
            "Today is Friday, December 4, 2026 (IST, UTC+05:30).",
        )
        self.assertEqual(
            answer_local_datetime("What is the date today?", self.now),
            "Today is Friday, December 4, 2026 (IST, UTC+05:30).",
        )

    def test_answers_combined_date_and_time(self) -> None:
        self.assertEqual(
            answer_local_datetime("Tell me the date and time", self.now),
            "It is 4:39 PM (IST, UTC+05:30) on Friday, December 4, 2026.",
        )
        self.assertEqual(
            answer_local_datetime("What time and day is it?", self.now),
            "It is 4:39 PM (IST, UTC+05:30) on Friday, December 4, 2026.",
        )
        self.assertEqual(
            answer_local_datetime("What time and the day is it?", self.now),
            "It is 4:39 PM (IST, UTC+05:30) on Friday, December 4, 2026.",
        )

    def test_answers_today_date_and_day_without_inventing_a_time(self) -> None:
        self.assertEqual(
            answer_local_datetime("What is today's date and day?", self.now),
            "Today is Friday, December 4, 2026 (IST, UTC+05:30).",
        )

    def test_does_not_misclassify_time_complexity_as_clock_question(self) -> None:
        self.assertIsNone(answer_local_datetime("What is the time complexity?", self.now))
        self.assertIsNone(answer_local_datetime("How much time will this take?", self.now))

    def test_empty_and_unrelated_questions_are_not_handled(self) -> None:
        self.assertIsNone(answer_local_datetime("", self.now))
        self.assertIsNone(answer_local_datetime("Explain how a computer works.", self.now))


if __name__ == "__main__":
    unittest.main()
