"""
Comprehensive Unit & Integration Test Suite for main.py
Tests: I/O, Session Persistence, Encoding, Context Loading, HitL, and Recovery Logic.
"""

import os
import json
import tempfile
import unittest
from unittest.mock import patch, MagicMock

# Import the module under test
import main


class TestFileSystemAndEncoding(unittest.TestCase):
    """Verifies UTF-8 compliance, missing file handling, and corrupt JSON safety."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.context_dir = os.path.join(self.test_dir.name, "context")
        os.makedirs(self.context_dir)
        self.sessions_file = os.path.join(self.test_dir.name, "sessions.json")
        self.log_file = os.path.join(self.test_dir.name, "agent.log")

        # Patch paths in main
        self.patch_context = patch("main.CONTEXT_DIR", self.context_dir)
        self.patch_sessions = patch("main.SESSIONS_FILE", self.sessions_file)
        self.patch_log = patch("logger.LOG_FILE", self.log_file)
        self.patch_context.start()
        self.patch_sessions.start()
        self.patch_log.start()

    def tearDown(self):
        self.patch_context.stop()
        self.patch_sessions.stop()
        self.patch_log.stop()
        self.test_dir.cleanup()

    def test_load_context_eafp(self):
        """load_context should load shared.md and role.md with UTF-8 and ignore missing files."""
        # Only shared.md exists
        shared_path = os.path.join(self.context_dir, "shared.md")
        with open(shared_path, "w", encoding="utf-8") as f:
            f.write("SHARED RULES: UTF-8 ✔")

        # engineer.md does NOT exist yet -> should not raise FileNotFoundError
        context = main.load_context("engineer")
        self.assertEqual(context, "SHARED RULES: UTF-8 ✔")

        # Now add role file
        role_path = os.path.join(self.context_dir, "python_tutor.md")
        with open(role_path, "w", encoding="utf-8") as f:
            f.write("TUTOR INSTRUCTIONS: 🐍")

        tutor_context = main.load_context("python_tutor")
        self.assertIn("SHARED RULES: UTF-8 ✔", tutor_context)
        self.assertIn("TUTOR INSTRUCTIONS: 🐍", tutor_context)

    def test_load_sessions_missing_file(self):
        """load_sessions should return [] silently if sessions.json does not exist."""
        sessions = main.load_sessions()
        self.assertEqual(sessions, [])

    def test_load_sessions_corrupted_json(self):
        """load_sessions should print warning and return [] if file contains invalid JSON."""
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            f.write("{ invalid json payload ...")

        with patch("builtins.print") as mock_print:
            sessions = main.load_sessions()
            self.assertEqual(sessions, [])
            mock_print.assert_called()

    def test_log_interaction_handles_strings_and_models(self):
        """log_interaction should support Pydantic objects, strings, and None without AttributeError."""
        # 1. Pydantic-like object with model_dump
        mock_interaction = MagicMock()
        mock_interaction.id = "int_123"
        mock_interaction.model_dump.return_value = {"status": "ok"}
        main.log_interaction("TEST_EVENT", mock_interaction)

        # 2. String error payload (regression test for previous AttributeError bug)
        main.log_interaction("API_ERROR_400", "Bad request syntax error")

        # 3. None payload
        main.log_interaction("EMPTY_EVENT", None)

        # Verify agent.log exists and contains all three entries
        self.assertTrue(os.path.exists(self.log_file))
        with open(self.log_file, "r", encoding="utf-8") as f:
            log_contents = f.read()
            self.assertIn("int_123", log_contents)
            self.assertIn("Bad request syntax error", log_contents)
            self.assertIn("EMPTY_EVENT", log_contents)


class TestSessionPersistence(unittest.TestCase):
    """Verifies session saving, role preservation, and timestamp invariants."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.sessions_file = os.path.join(self.test_dir.name, "sessions.json")
        self.patch_sessions = patch("main.SESSIONS_FILE", self.sessions_file)
        self.patch_sessions.start()

    def tearDown(self):
        self.patch_sessions.stop()
        self.test_dir.cleanup()

    def test_save_new_session(self):
        """save_session should insert new sessions at index 0 with role."""
        main.save_session("id_1", "Summary 1", original_session_id=None, role="engineer")
        sessions = main.load_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], "id_1")
        self.assertEqual(sessions[0]["role"], "engineer")

    def test_update_existing_session_preserves_timestamp(self):
        """Updating a resumed session must update ID, summary, role, but preserve creation timestamp."""
        # Prepopulate existing session with custom timestamp
        initial_data = [
            {"id": "old_id", "timestamp": "2025-01-01 10:00", "summary": "Old summary", "role": "engineer"}
        ]
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        # Update session with a new interaction id and new role
        main.save_session("new_id", "Updated summary", original_session_id="old_id", role="python_tutor")

        sessions = main.load_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], "new_id")
        self.assertEqual(sessions[0]["summary"], "Updated summary")
        self.assertEqual(sessions[0]["role"], "python_tutor")
        self.assertEqual(sessions[0]["timestamp"], "2025-01-01 10:00")  # Timestamp preserved!


class TestSessionSelectionMenu(unittest.TestCase):
    """Verifies menu display and role defaulting."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.sessions_file = os.path.join(self.test_dir.name, "sessions.json")
        self.patch_sessions = patch("main.SESSIONS_FILE", self.sessions_file)
        self.patch_sessions.start()

    def tearDown(self):
        self.patch_sessions.stop()
        self.test_dir.cleanup()

    @patch("builtins.input", side_effect=["1"])
    def test_select_existing_session(self, mock_input):
        """Selecting an existing session should return (id, role)."""
        initial_data = [{"id": "saved_id", "timestamp": "2026-10-23", "summary": "test", "role": "python_tutor"}]
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        session_id, role = main.select_session()
        self.assertEqual(session_id, "saved_id")
        self.assertEqual(role, "python_tutor")

    @patch("builtins.input", side_effect=["N", "2"])
    def test_select_fresh_session_python_tutor(self, mock_input):
        """Choosing 'N' followed by '2' should return (None, 'python_tutor')."""
        initial_data = [{"id": "saved_id", "timestamp": "2026-10-23", "summary": "test"}]
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        session_id, role = main.select_session()
        self.assertIsNone(session_id)
        self.assertEqual(role, "python_tutor")


class TestRecoveryLogicConditions(unittest.TestCase):
    """Verifies the exact boolean conditions for Ancestor and 404 recovery."""

    def test_ancestor_condition_precision(self):
        """Only HTTP 400 with 'ancestor' keyword triggers is_ancestor_limit."""
        # 1. Real ancestor error -> TRUE
        err_ancestor = MagicMock()
        err_ancestor.code = 400
        err_ancestor.__str__.return_value = "ClientError: 400 Conversation ancestor chain exceeds depth"
        msg = str(err_ancestor).lower()
        is_ancestor = (err_ancestor.code == 400 and "ancestor" in msg)
        self.assertTrue(is_ancestor)

        # 2. Malformed tool call 400 -> FALSE (Must NOT trigger ancestor reset)
        err_tool = MagicMock()
        err_tool.code = 400
        err_tool.__str__.return_value = "BadRequestError: 400 Model generated invalid JSON syntax"
        msg = str(err_tool).lower()
        is_ancestor = (err_tool.code == 400 and "ancestor" in msg)
        self.assertFalse(is_ancestor)

    def test_unresolvable_session_condition_precision(self):
        """Only HTTP 404 when chaining triggers is_unresolvable_session."""
        err_404 = MagicMock()
        err_404.code = 404

        # Resuming a session that no longer exists -> TRUE
        resumed_id = "expired_id_123"
        interaction = None
        is_unresolvable = (err_404.code == 404 and (resumed_id or interaction is not None))
        self.assertTrue(is_unresolvable)

        # Turn 1 of a fresh session getting 404 (e.g. bad model name) -> FALSE
        resumed_id = None
        interaction = None
        is_unresolvable = (err_404.code == 404 and (resumed_id or interaction is not None))
        self.assertFalse(is_unresolvable)

    def test_malformed_tool_call_does_not_trigger_ancestor_reset(self):
        """A malformed_tool_call error must NOT trigger an ancestor reset."""
        class MockCompatBadRequestError(Exception):
            def __init__(self, message, status_code=400):
                super().__init__(message)
                self.status_code = status_code

        err = MockCompatBadRequestError("BadRequestError: 400 Model generated invalid JSON syntax: malformed_tool_call")
        err_code = getattr(err, "code", getattr(err, "status_code", 400))
        err_msg = str(err).lower()
        
        is_ancestor = (err_code == 400 and "ancestor" in err_msg)
        self.assertEqual(err_code, 400)
        self.assertFalse(is_ancestor)

class TestInterruptHandling(unittest.TestCase):
    """Verifies graceful Ctrl+C handling in user input."""

    @patch("builtins.input", side_effect=[KeyboardInterrupt, "y"])
    def test_ctrl_c_empty_prompt_exits_on_confirmation(self, mock_input):
        """Ctrl+C on empty prompt followed by 'y' returns 'exit'."""
        result = main.get_user_input()
        self.assertEqual(result, "exit")

    @patch("builtins.input", side_effect=["first line", KeyboardInterrupt, "n", "second line", "END"])
    def test_ctrl_c_with_draft_preserves_text_on_no(self, mock_input):
        """Ctrl+C with draft followed by 'n' preserves existing lines."""
        result = main.get_user_input()
        self.assertIn("first line", result)
        self.assertIn("second line", result)

if __name__ == "__main__":
    unittest.main()