import json
import tempfile
import unittest
from pathlib import Path

from hybrid_intelligence import (
    AIUsageTracker,
    HybridContextManager,
    HybridIntelligenceSettings,
    classify_task,
    select_ollama_model,
    select_provider,
)


class HybridIntelligenceTests(unittest.TestCase):
    def test_task_classifier_covers_supported_request_categories(self) -> None:
        cases = {
            "Help me debug this Python function": "coding_assistance",
            "Explain how this protocol works": "technical_explanation",
            "Summarize this document": "document_summarization",
            "According to the uploaded PDF, what is the rule?": "document_question_answering",
            "Research evidence and compare the sources": "research_assistance",
            "Plan my study schedule": "personal_planning",
            "Analyze this project repository": "project_analysis",
            "Hello, how are you?": "general_conversation",
        }
        for prompt, expected in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(classify_task(prompt), expected)

    def test_provider_selection_is_local_first_and_preference_bounded(self) -> None:
        self.assertEqual(
            select_provider("general_conversation", "OPENAI", True, "OPENAI", True),
            "OLLAMA",
        )
        self.assertEqual(
            select_provider("coding_assistance", "OPENAI", True, "OLLAMA", True),
            "OPENAI",
        )
        self.assertEqual(
            select_provider("coding_assistance", "OLLAMA", True, "OPENAI", True),
            "OLLAMA",
        )
        self.assertEqual(
            select_provider("general_conversation", "OLLAMA", False, "OPENAI", True),
            "OPENAI",
        )
        self.assertEqual(
            select_provider("coding_assistance", "OPENAI", True, "OPENAI", False),
            "OLLAMA",
        )
        self.assertEqual(
            select_provider("general_conversation", "OLLAMA", False, "OPENAI", False),
            "OPENAI",
        )

    def test_model_selection_uses_installed_preference_and_safe_task_fallback(self) -> None:
        installed = ["nomic-embed-text:latest", "qwen3:4b", "qwen2.5-coder:7b"]
        self.assertEqual(
            select_ollama_model("coding_assistance", "qwen2.5-coder:7b", installed, "qwen3:4b"),
            "qwen2.5-coder:7b",
        )
        self.assertEqual(
            select_ollama_model("coding_assistance", None, installed, "missing:4b"),
            "qwen3:4b",
        )
        self.assertEqual(
            select_ollama_model("general_conversation", None, [], "qwen3:4b"),
            "qwen3:4b",
        )
        self.assertEqual(
            select_ollama_model("general_conversation", None, ["nomic-embed-text:latest"], "qwen3:4b"),
            "qwen3:4b",
        )

    def test_settings_default_local_and_write_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "hybrid.json"
            settings = HybridIntelligenceSettings(path)
            self.assertEqual(
                settings.status(),
                {
                    "preferredProvider": "OLLAMA",
                    "automaticRouting": True,
                    "cloudFallback": False,
                    "projectCloudSharing": False,
                    "selectedOllamaModel": "",
                    "selectedOpenAIModel": "",
                },
            )
            updated = settings.update({
                "preferredProvider": "OPENAI",
                "cloudFallback": True,
                "projectCloudSharing": True,
            })
            self.assertEqual(updated["preferredProvider"], "OPENAI")
            self.assertTrue(updated["cloudFallback"])
            self.assertTrue(updated["projectCloudSharing"])
            self.assertTrue(path.is_file())
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_settings_reject_unknown_fields_and_invalid_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings = HybridIntelligenceSettings(Path(temporary_directory) / "hybrid.json")
            with self.assertRaisesRegex(ValueError, "Unknown AI setting"):
                settings.update({"apiKey": "must not be stored"})
            with self.assertRaisesRegex(ValueError, "must be a boolean"):
                settings.update({"cloudFallback": "yes"})
            with self.assertRaisesRegex(ValueError, "OLLAMA or OPENAI"):
                settings.update({"preferredProvider": "REMOTE"})

    def test_corrupted_settings_fail_closed_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "hybrid.json"
            path.write_text("{bad json", encoding="utf-8")
            settings = HybridIntelligenceSettings(path)
            result = settings.status()
            self.assertFalse(result["cloudFallback"])
            self.assertFalse(result["projectCloudSharing"])
            self.assertIn("safe defaults", result["warning"])
            self.assertEqual(path.read_text(encoding="utf-8"), "{bad json")

    def test_invalid_persisted_setting_values_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "hybrid.json"
            path.write_text(json.dumps({
                "preferredProvider": [],
                "cloudFallback": "true",
                "projectCloudSharing": True,
            }), encoding="utf-8")
            result = HybridIntelligenceSettings(path).status()
        self.assertEqual(result["preferredProvider"], "OLLAMA")
        self.assertFalse(result["cloudFallback"])
        self.assertTrue(result["projectCloudSharing"])

    def test_usage_tracker_reports_counts_errors_and_measured_average(self) -> None:
        tracker = AIUsageTracker()
        tracker.record("OLLAMA", 100)
        tracker.record("OPENAI", 300, failed=True)
        self.assertEqual(tracker.snapshot(), {
            "requestCount": 2,
            "errorCount": 1,
            "averageResponseTimeMs": 200.0,
            "providerRequests": {"OLLAMA": 1, "OPENAI": 1},
            "providerErrors": {"OLLAMA": 0, "OPENAI": 1},
            "usageScope": "Current backend process; counts reset when CLIRO restarts.",
        })

    def test_context_manager_applies_cloud_consent_deduplication_and_bounds(self) -> None:
        manager = HybridContextManager()
        cloud_prompt = manager.compose(
            "Question?",
            {
                "personal memory": "Preferred language: Tamil\nRepeated fact",
                "project workspace": "Project code\nRepeated fact",
            },
            "OPENAI",
            {"personal memory"},
        )
        self.assertIn("Preferred language: Tamil", cloud_prompt)
        self.assertNotIn("Project code", cloud_prompt)
        self.assertEqual(cloud_prompt.count("Repeated fact"), 1)
        self.assertIn("Question?", cloud_prompt)

        bounded = manager.compose(
            "Prompt",
            {"document excerpts": "x" * (manager.MAX_CONTEXT_CHARS * 2)},
            "OLLAMA",
        )
        self.assertLess(len(bounded), manager.MAX_CONTEXT_CHARS + 200)


if __name__ == "__main__":
    unittest.main()
