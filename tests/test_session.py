"""
Unit Test Suite for session.py
Tests: JSON persistence, corrupt file recovery, role tagging,
timestamp preservation, and startup menu selection.
"""

import json
import os
import tempfile
import unittest
from unittest.mock import patch

import session

class TestSessionPersistence(unittest.TestCase):
    """Verifies session saving, role preservation, and timestamp invariants."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.sessions_file = os.path.join(self.test_dir.name, "sessions.json")
        self.patch_sessions = patch("session.SESSIONS_FILE", self.sessions_file)
        self.patch_sessions.start()

    def tearDown(self):
        self.patch_sessions.stop()
        self.test_dir.cleanup()

    def test_load_sessions_missing_file(self):
        """load_sessions should return [] silently if sessions.json does not exist."""
        sessions = session.load_sessions()
        self.assertEqual(sessions, [])

    def test_load_sessions_corrupted_json(self):
        """load_sessions should print warning and return [] if file contains invalid JSON."""
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            f.write("{invalid json...")
        sessions = session.load_sessions()
        self.assertEqual(sessions, [])

    def test_save_new_session(self):
        """save_session should insert new sessions at index 0 with role."""
        session.save_session("id_1", "Summary 1", original_session_id=None, role="engineer")
        sessions = session.load_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], "id_1")
        self.assertEqual(sessions[0]["role"], "engineer")

    def test_update_existing_session_preserves_timestamp(self):
        """Updating a resumed session must update ID, summary, role, but preserve creation timestamp."""
        initial_data = [
            {"id": "old_id", "timestamp": "2025-01-01 10:00", "summary": "Old summary", "role": "engineer"}
        ]
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        session.save_session("new_id", "Updated summary", original_session_id="old_id", role="python_tutor")

        sessions = session.load_sessions()
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["id"], "new_id")
        self.assertEqual(sessions[0]["summary"], "Updated summary")
        self.assertEqual(sessions[0]["role"], "python_tutor")
        self.assertEqual(sessions[0]["timestamp"], "2025-01-01 10:00")


class TestSessionSelectionMenu(unittest.TestCase):
    """Verifies menu display and role defaulting."""

    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.sessions_file = os.path.join(self.test_dir.name, "sessions.json")
        self.patch_sessions = patch("session.SESSIONS_FILE", self.sessions_file)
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

        session_id, role = session.select_session()
        self.assertEqual(session_id, "saved_id")
        self.assertEqual(role, "python_tutor")

    @patch("builtins.input", side_effect=["N", "2"])
    def test_select_fresh_session_python_tutor(self, mock_input):
        """Choosing 'N' followed by '2' should return (None, 'python_tutor')."""
        initial_data = [{"id": "saved_id", "timestamp": "2026-10-23", "summary": "test"}]
        with open(self.sessions_file, "w", encoding="utf-8") as f:
            json.dump(initial_data, f)

        session_id, role = session.select_session()
        self.assertIsNone(session_id)
        self.assertEqual(role, "python_tutor")


if __name__ == "__main__":
    unittest.main()