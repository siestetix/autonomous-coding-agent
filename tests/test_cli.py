"""
Unit Test Suite for cli.py
Tests: Multiline input, Ctrl+C draft preservation, and exit confirmations.
"""

import unittest
from unittest.mock import patch
import cli

class TestInterruptHandling(unittest.TestCase):
    """Verifies graceful Ctrl+C handling in user input."""

    @patch("builtins.input", side_effect=[KeyboardInterrupt, "y"])
    def test_ctrl_c_empty_prompt_exits_on_confirmation(self, mock_input):
        """Ctrl+C on empty prompt followed by 'y' returns 'exit'."""
        result = cli.get_user_input()
        self.assertEqual(result, "exit")

    @patch("builtins.input", side_effect=["first line", KeyboardInterrupt, "n", "second line", "END"])
    def test_ctrl_c_with_draft_preserves_text_on_no(self, mock_input):
        """Ctrl+C with draft followed by 'n' preserves existing lines."""
        result = cli.get_user_input()
        self.assertIn("first line", result)
        self.assertIn("second line", result)

if __name__ == "__main__":
    unittest.main()