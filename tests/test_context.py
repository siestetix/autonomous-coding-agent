"""
Unit Test Suite for context.py
Tests: Loading shared.md and role-specific markdown system instructions.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import context

class TestContextLoader(unittest.TestCase):
    """Verifies loading markdown guidelines with UTF-8 encoding and EAFP handling."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.context_dir = Path(self.temp_dir.name) / "context"
        os.makedirs(self.context_dir)

        self.patch_context = patch("context.CONTEXT_DIR", self.context_dir)
        self.patch_context.start()

    def tearDown(self):
        self.patch_context.stop()
        self.temp_dir.cleanup()

    def test_load_context_eafp(self):
        """load_context should load shared.md and role.md with UTF-8 and ignore missing files."""
        shared_path = self.context_dir / "shared.md"
        shared_path.write_text("SHARED RULES: UTF-8 ✔", encoding="utf-8")

        # engineer.md does NOT exist yet -> should not raise FileNotFoundError
        result = context.load_context("engineer")
        self.assertEqual(result, "SHARED RULES: UTF-8 ✔")

        # Now add role file
        role_path = self.context_dir / "python_tutor.md"
        role_path.write_text("TUTOR INSTRUCTIONS: 🐍", encoding="utf-8")

        tutor_context = context.load_context("python_tutor")
        self.assertIn("SHARED RULES: UTF-8 ✔", tutor_context)
        self.assertIn("TUTOR INSTRUCTIONS: 🐍", tutor_context)

    def test_load_context_with_scratchpad(self):
        """load_context should load scratchpad.md when present and ignore when absent."""
        # Absent scratchpad should not fail
        initial = context.load_context("engineer")
        self.assertEqual(initial, "")

        # Add scratchpad
        scratchpad_path = self.context_dir / "scratchpad.md"
        scratchpad_path.write_text("ACTIVE SCRATCHPAD: In-flight task", encoding="utf-8")

        with_scratchpad = context.load_context("engineer")
        self.assertIn("ACTIVE SCRATCHPAD: In-flight task", with_scratchpad)


if __name__ == "__main__":
    unittest.main()