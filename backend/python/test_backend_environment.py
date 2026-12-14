from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend_environment import load_backend_environment


class BackendEnvironmentTests(unittest.TestCase):
    def test_reads_backend_dotenv_without_overriding_process_environment(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            env_file = Path(temporary_directory) / ".env"
            env_file.write_text(
                "OPENAI_API_KEY='test-value'\n"
                "OLLAMA_MODEL=qwen3:2test\n"
                "INVALID LINE\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"OLLAMA_MODEL": "process-model"}, clear=False):
                os.environ.pop("OPENAI_API_KEY", None)
                loaded = load_backend_environment(Path(temporary_directory))
                self.assertEqual(loaded, env_file)
                self.assertEqual(os.environ["OPENAI_API_KEY"], "test-value")
                self.assertEqual(os.environ["OLLAMA_MODEL"], "process-model")
                os.environ.pop("OPENAI_API_KEY", None)

    def test_missing_dotenv_file_is_not_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            env_file = Path(temporary_directory) / ".env"
            self.assertEqual(load_backend_environment(Path(temporary_directory)), env_file)
            self.assertFalse(env_file.exists())


if __name__ == "__main__":
    unittest.main()
