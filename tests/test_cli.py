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


class TestFormatToolPreview(unittest.TestCase):
    """Verifies visual preview formatting for HitL approval-gated tools."""

    def test_format_execute_python_code(self):
        """Formats execute_python_code with line numbers."""
        title, body = cli.format_tool_preview("execute_python_code", {"code": "x = 1\ny = 2"})
        self.assertEqual(title, "[PROPOSED CODE FOR SANDBOX EXECUTION]")
        self.assertIn("  1 | x = 1", body)
        self.assertIn("  2 | y = 2", body)

    def test_format_write_file(self):
        """Formats write_file with file path title and diff body."""
        title, body = cli.format_tool_preview("write_file", {"path": "test.txt", "content": "hello\n"})
        self.assertEqual(title, "[PROPOSED FILE MODIFICATION]: test.txt")
        self.assertIn("+++ b/test.txt", body)

    def test_format_patch_file(self):
        """Formats patch_file with path title."""
        title, body = cli.format_tool_preview(
            "patch_file",
            {"path": "non_existent.py", "search_block": "a", "replace_block": "b"}
        )
        self.assertEqual(title, "[PROPOSED PATCH MODIFICATION]: non_existent.py")
        self.assertIn("File 'non_existent.py' not found", body)

    def test_format_unknown_tool_returns_none(self):
        """Unknown tools return None, None to fallback to raw arguments."""
        title, body = cli.format_tool_preview("unknown_tool", {"foo": "bar"})
        self.assertIsNone(title)
        self.assertIsNone(body)


if __name__ == "__main__":
    unittest.main()