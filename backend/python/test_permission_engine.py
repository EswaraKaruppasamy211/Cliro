from __future__ import annotations

import unittest

from computer_action_planner import authorize_computer_action_plan, plan_computer_action
from permission_engine import PermissionEngine, PermissionLevel, ToolAction, required_permission


class PermissionEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = PermissionEngine()

    def test_safe_and_low_risk_actions_are_allowed_without_approval(self) -> None:
        for level in (PermissionLevel.SAFE_READ, PermissionLevel.LOW_RISK):
            self.assertTrue(self.engine.check_permission(ToolAction("read", level, "test")))

    def test_protected_actions_require_explicit_approval_and_single_flag(self) -> None:
        action = ToolAction(
            "computer.CLOSE_APPLICATION",
            PermissionLevel.APPROVAL_REQUIRED,
            "Close one application",
        )
        self.assertFalse(self.engine.check_permission(action))
        self.assertTrue(self.engine.check_permission(ToolAction(
            action.name,
            action.level,
            action.description,
            approval_granted=True,
        )))

    def test_high_risk_and_blocked_actions_are_never_allowed(self) -> None:
        for level in (PermissionLevel.HIGH_RISK, PermissionLevel.BLOCKED):
            self.assertFalse(self.engine.check_permission(ToolAction("danger", level, "test", True)))

    def test_action_policy_matches_existing_protected_computer_actions(self) -> None:
        self.assertEqual(required_permission("CLOSE_APPLICATION"), PermissionLevel.APPROVAL_REQUIRED)
        self.assertEqual(required_permission("CLOSE_FOREGROUND_WINDOW"), PermissionLevel.APPROVAL_REQUIRED)
        self.assertEqual(required_permission("MINIMIZE_ALL_WINDOWS"), PermissionLevel.APPROVAL_REQUIRED)
        self.assertEqual(required_permission("LOCK_WORKSTATION"), PermissionLevel.APPROVAL_REQUIRED)
        self.assertEqual(required_permission("PRESS_KEY", "CTRL_V"), PermissionLevel.APPROVAL_REQUIRED)
        self.assertEqual(required_permission("PRESS_KEY", "VOLUME_UP"), PermissionLevel.LOW_RISK)
        self.assertEqual(required_permission("PRESS_KEY", "VOLUME_DOWN"), PermissionLevel.LOW_RISK)
        self.assertEqual(required_permission("OPEN_APPLICATION"), PermissionLevel.LOW_RISK)
        self.assertEqual(required_permission("UNKNOWN_ACTION"), PermissionLevel.BLOCKED)

    def test_action_planner_preserves_safe_allowlists_and_blocks_shell_mouse_actions(self) -> None:
        self.assertEqual(
            plan_computer_action("Open Downloads"),
            {"actions": [{"type": "OPEN_FOLDER", "folder": "Downloads"}]},
        )
        self.assertEqual(
            plan_computer_action("Press Ctrl+A"),
            {"actions": [{"type": "PRESS_KEY", "key": "CTRL_A"}]},
        )
        self.assertEqual(
            plan_computer_action("Open Antigravity"),
            {"actions": [{"type": "OPEN_APPLICATION", "application": "Antigravity"}]},
        )
        self.assertIn("cannot execute shell", plan_computer_action("Run PowerShell")["unsupported"])
        self.assertIn("semantic UI target", plan_computer_action("Click the screen")["unsupported"])

    def test_whatsapp_send_requests_are_explicitly_unavailable(self) -> None:
        for prompt in (
            "Send hi to Muthu in WhatsApp",
            "Could you send hello on WhatsApp?",
            "Open WhatsApp and text Muthu: Hi",
        ):
            with self.subTest(prompt=prompt):
                plan = plan_computer_action(prompt)
                self.assertIsNotNone(plan)
                self.assertIn("did not send", plan["unsupported"])
                self.assertNotIn("actions", plan)

    def test_planned_close_is_rejected_without_approval_and_allowed_with_it(self) -> None:
        plan = plan_computer_action("Close Notepad")
        self.assertIsNotNone(plan)
        self.assertFalse(authorize_computer_action_plan(plan, False, self.engine))
        self.assertTrue(authorize_computer_action_plan(plan, True, self.engine))

    def test_invalid_or_overlong_action_plans_are_denied(self) -> None:
        self.assertFalse(authorize_computer_action_plan({"actions": []}, True, self.engine))
        self.assertFalse(authorize_computer_action_plan(
            {"actions": [{"type": "OPEN_APPLICATION", "application": "Notepad"}] * 9},
            True,
            self.engine,
        ))
        self.assertFalse(authorize_computer_action_plan(
            {"actions": [{"type": "INVENTED_ACTION"}]},
            True,
            self.engine,
        ))


if __name__ == "__main__":
    unittest.main()
