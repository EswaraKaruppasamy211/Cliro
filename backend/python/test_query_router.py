from __future__ import annotations

import unittest

from query_router import is_current_fact_query, is_openai_founder_query, should_use_legacy_route


class QueryRouterTests(unittest.TestCase):
    def test_current_facts_and_founder_questions_stay_on_verified_legacy_route(self) -> None:
        self.assertTrue(is_current_fact_query("Who is the current Chief Minister of Tamil Nadu?"))
        self.assertTrue(is_current_fact_query("How is the CM of tamilnadu?"))
        self.assertTrue(should_use_legacy_route("How is the CM of tamilnadu?"))
        self.assertTrue(should_use_legacy_route("What is the latest version of Node.js?"))
        self.assertTrue(is_openai_founder_query("Who founded OpenAI?"))
        self.assertTrue(should_use_legacy_route("Who founded OpenAI?"))

    def test_historical_and_educational_questions_are_not_current_fact_queries(self) -> None:
        self.assertFalse(is_current_fact_query("Who was the first Chief Minister of Tamil Nadu?"))
        self.assertFalse(is_current_fact_query("What is a Chief Minister?"))

    def test_action_and_project_requests_keep_existing_tool_and_approval_routes(self) -> None:
        for prompt in (
            "Create a Python project called Demo",
            "Open Notepad",
            "Close Notepad",
            "Show my CPU",
            "இந்த project run பண்ணு",
        ):
            self.assertTrue(should_use_legacy_route(prompt), prompt)

    def test_ordinary_chat_and_stable_facts_use_python_language_providers(self) -> None:
        self.assertFalse(should_use_legacy_route("Explain how inheritance works."))
        self.assertFalse(should_use_legacy_route("What is an operating system?"))
        self.assertFalse(should_use_legacy_route("Explain RAM in simple terms."))
        self.assertTrue(should_use_legacy_route("Show CPU"))
        self.assertTrue(should_use_legacy_route("How much RAM is in use?"))


if __name__ == "__main__":
    unittest.main()
