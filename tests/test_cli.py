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


class TestBuildToolPreview(unittest.TestCase):
    """Verifies structured visual preview building for HitL approval-gated tools."""

    def test_build_execute_python_code(self):
        """Formats execute_python_code with line numbers and no error."""
        preview = cli.build_tool_preview("execute_python_code", {"code": "x = 1\ny = 2"})
        self.assertEqual(preview.title, "[PROPOSED CODE FOR SANDBOX EXECUTION]")
        self.assertIsNotNone(preview.body)
        self.assertIn("  1 | x = 1", preview.body)
        self.assertIn("  2 | y = 2", preview.body)
        self.assertIsNone(preview.error)

    def test_build_write_file(self):
        """Formats write_file with file path title, diff body, and no error."""
        preview = cli.build_tool_preview("write_file", {"path": "test.txt", "content": "hello\n"})
        self.assertEqual(preview.title, "[PROPOSED FILE MODIFICATION]: test.txt")
        self.assertIsNotNone(preview.body)
        self.assertIn("+++ b/test.txt", preview.body)
        self.assertIsNone(preview.error)

    def test_build_patch_file_missing_target(self):
        """Missing patch_file target populates structured error and None body."""
        preview = cli.build_tool_preview(
            "patch_file",
            {"path": "non_existent.py", "search_block": "a", "replace_block": "b"}
        )
        self.assertEqual(preview.title, "[PROPOSED PATCH MODIFICATION]: non_existent.py")
        self.assertIsNone(preview.body)
        self.assertIsNotNone(preview.error)
        self.assertIn("File 'non_existent.py' not found", preview.error)

    def test_build_read_file_missing_target(self):
        """Missing read_file target populates structured error and None body."""
        preview = cli.build_tool_preview("read_file", {"path": "missing.py"})
        self.assertEqual(preview.title, "[APPROVAL REQUIRED TO READ FILE]: missing.py")
        self.assertIsNone(preview.body)
        self.assertEqual(preview.error, "File 'missing.py' not found")

    def test_build_unknown_tool_returns_none(self):
        """Unknown tools return empty ToolPreview to fallback to raw arguments."""
        preview = cli.build_tool_preview("unknown_tool", {"foo": "bar"})
        self.assertEqual(preview, cli.ToolPreview(None, None, None))


if __name__ == "__main__":
    unittest.main()