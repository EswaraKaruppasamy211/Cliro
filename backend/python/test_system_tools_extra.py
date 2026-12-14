from __future__ import annotations

import http.client
import json
from http.server import ThreadingHTTPServer
import threading
import unittest
from unittest.mock import patch

import cliro_backend
from computer_action_runtime import execute_computer_action_plan
from query_router import is_network_query, is_process_query
from system_tools import (
    get_extended_system_details,
    get_network_status_answer,
    get_running_processes_answer,
)


class SystemToolsAndActionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), cliro_backend.CliroHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method: str, path: str, body: dict[str, object] | None = None) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def test_process_and_network_queries_route_to_python_system_tools(self) -> None:
        self.assertTrue(is_process_query("Show running processes"))
        self.assertTrue(is_network_query("Show network status"))

        status_proc, body_proc = self.request("POST", "/api/ai/chat", {"prompt": "Show running processes"})
        self.assertEqual(status_proc, 200)
        parsed_proc = json.loads(body_proc)
        self.assertEqual(parsed_proc["provider"], "PYTHON_SYSTEM_INFO")
        self.assertIn("processes", parsed_proc["answer"].lower())

        status_net, body_net = self.request("POST", "/api/ai/chat", {"prompt": "Show network status"})
        self.assertEqual(status_net, 200)
        parsed_net = json.loads(body_net)
        self.assertEqual(parsed_net["provider"], "PYTHON_SYSTEM_INFO")
        self.assertIn("network diagnostics", parsed_net["answer"].lower())

    def test_extended_system_details_endpoint_returns_live_python_telemetry(self) -> None:
        status, body = self.request("GET", "/api/system/details")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["status"], "online")
        self.assertIn("uptime", data)
        self.assertIn("volumes", data)
        self.assertIn("network", data)
        self.assertIn("topProcesses", data)
        self.assertIsInstance(get_extended_system_details()["topProcesses"], list)
        self.assertTrue(get_running_processes_answer())
        self.assertTrue(get_network_status_answer())

    def test_windows_settings_uri_launches_safely(self) -> None:
        with (
            patch("computer_action_runtime.os.name", "nt"),
            patch("computer_action_runtime.os.startfile") as startfile,
        ):
            result = execute_computer_action_plan({
                "actions": [{"type": "OPEN_APPLICATION", "application": "Settings"}],
            })
        self.assertEqual(result["type"], "APPLICATION_OPENED")
        self.assertTrue(result["verified"])
        startfile.assert_called_once_with("ms-settings:")

    def test_coding_write_prompts_route_to_ai_instead_of_type_text(self) -> None:
        from computer_action_planner import plan_computer_action
        from query_router import should_use_legacy_route

        for prompt in (
            "write a calculator program using html,css,js in a single file .",
            "write a python program to add two numbers",
        ):
            self.assertIsNone(plan_computer_action(prompt))
            self.assertFalse(should_use_legacy_route(prompt))

        self.assertEqual(
            plan_computer_action("type hello world"),
            {"actions": [{"type": "TYPE_TEXT", "text": "hello world"}]},
        )

    def test_chat_project_creation_shows_ai_plan_and_waits_for_approval(self) -> None:
        plan = {
            "summary": "A modular calculator.",
            "architecture": ["Input parsing", "Calculation logic"],
            "directories": [],
            "files": [
                {"path": "main.py", "purpose": "Application entry point"},
                {"path": "README.md", "purpose": "Setup and run instructions"},
                {"path": "requirements.txt", "purpose": "Dependencies"},
            ],
            "dependencies": [],
            "runInstructions": ["python main.py"],
        }
        project = {"id": "test-project", "name": "CalcApp", "path": r"E:\CLIROProjects\CalcApp"}
        generated = {
            "project": project,
            "snapshot": {"project": project, "files": [{"path": "main.py"}]},
            "generation": {"status": "COMPLETED", "filesPopulated": ["main.py"]},
        }
        prompt = "create a python project called CalcApp for adding two numbers"
        with (
            patch("cliro_backend.create_project_plan", return_value=plan) as plan_project,
            patch("cliro_backend.generate_and_create_project", return_value=generated) as generate,
        ):
            status1, body1 = self.request("POST", "/api/ai/chat", {"prompt": prompt})
            self.assertEqual(status1, 200)
            approval = json.loads(body1)
            self.assertEqual(approval["action"]["type"], "ACTION_APPROVAL_REQUIRED")
            self.assertEqual(approval["action"]["projectPlan"]["files"][0], "main.py")
            plan_project.assert_called_once()
            generate.assert_not_called()

            status2, body2 = self.request(
                "POST",
                "/api/ai/chat",
                {
                    "prompt": prompt,
                    "approvalGranted": True,
                    "approvalRequestId": approval["action"]["approvalRequestId"],
                },
            )
        self.assertEqual(status2, 200)
        created = json.loads(body2)["projectResult"]
        self.assertTrue(created["verified"])
        self.assertEqual(created["generation"]["filesPopulated"], ["main.py"])
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs["project_plan"], plan)

    def test_chat_project_creation_fails_closed_when_ollama_cannot_plan(self) -> None:
        from project_generator import ProjectGenerationError

        with patch(
            "cliro_backend.create_project_plan",
            side_effect=ProjectGenerationError("Ollama is offline"),
        ), patch("cliro_backend.generate_and_create_project") as generate:
            status, body = self.request(
                "POST",
                "/api/ai/chat",
                {"prompt": "create a python project called NoAiProject"},
            )

        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result["action"]["type"], "ACTION_FAILED")
        self.assertIn("Ollama is offline", result["action"]["message"])
        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
