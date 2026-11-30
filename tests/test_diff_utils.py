"""
Unit Test Suite for diff_utils.py
Tests: Unified diff generation for new files, modified files, and ANSI terminal colorization.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import diff_utils


class TestDiffUtils(unittest.TestCase):
    """Verifies Git-style diff generation and colorization."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace_path = Path(self.temp_dir.name).resolve()
        self.patch_workspace = patch("tools.WORKSPACE_DIR", self.workspace_path)
        self.patch_workspace.start()

    def tearDown(self):
        self.patch_workspace.stop()
        self.temp_dir.cleanup()

    def test_diff_new_file_shows_all_additions(self):
        """Diffing a non-existent file shows /dev/null to b/file with '+' lines."""
        diff = diff_utils.generate_unified_diff("new.py", "print('hello')\n")
        self.assertIn("--- /dev/null", diff)
        self.assertIn("+++ b/new.py", diff)
        self.assertIn("+print('hello')", diff)

    def test_diff_existing_file_shows_modifications(self):
        """Diffing an existing file shows '-' for deleted lines and '+' for added lines."""
        target = self.workspace_path / "app.py"
        target.write_text("def run():\n    return False\n", encoding="utf-8")

        new_content = "def run():\n    return True\n"
        diff = diff_utils.generate_unified_diff("app.py", new_content)

        self.assertIn("--- a/app.py", diff)
        self.assertIn("+++ b/app.py", diff)
        self.assertIn("-    return False", diff)
        self.assertIn("+    return True", diff)

    def test_diff_no_changes_returns_marker(self):
        """Diffing identical content returns '(no changes)'."""
        target = self.workspace_path / "same.txt"
        target.write_text("exact content\n", encoding="utf-8")

        diff = diff_utils.generate_unified_diff("same.txt", "exact content\n")
        self.assertEqual(diff, "(no changes)")

    def test_colorize_diff_applies_ansi_colors(self):
        """colorize_diff wraps additions in green and deletions in red with ANSI codes."""
        raw_diff = "--- a/test\n+++ b/test\n@@ -1 +1 @@\n-old\n+new\n"
        colored = diff_utils.colorize_diff(raw_diff)

        # Green code for additions
        self.assertIn("\033[32m+new\033[0m", colored)
        # Red code for deletions
        self.assertIn("\033[31m-old\033[0m", colored)
        # Cyan code for hunk headers
        self.assertIn("\033[36m@@ -1 +1 @@\033[0m", colored)

    def test_generate_patch_diff_empty_search_block_fails(self):
        """Empty search_block returns (None, error)."""
        diff, error = diff_utils.generate_patch_diff("some_file.py", "", "replacement")
        self.assertIsNone(diff)
        self.assertIsNotNone(error)
        self.assertIn("search_block cannot be empty", error)

    def test_generate_patch_diff_missing_file_fails(self):
        """Missing target file returns (None, error)."""
        diff, error = diff_utils.generate_patch_diff("missing.py", "a", "b")
        self.assertIsNone(diff)
        self.assertEqual(error, "File 'missing.py' not found")

    def test_generate_patch_diff_valid_returns_diff_and_none_error(self):
        """Valid patch returns unified diff text and None error."""
        target = self.workspace_path / "app.py"
        target.write_text("def run():\n    return False\n", encoding="utf-8")

        diff, error = diff_utils.generate_patch_diff("app.py", "    return False", "    return True")
        self.assertIsNone(error)
        self.assertIsNotNone(diff)
        self.assertIn("+    return True", diff)

    def test_generate_patch_diff_allows_error_text_in_content(self):
        """Files legitimately containing error marker text must still produce (diff, None)."""
        target = self.workspace_path / "errors.py"
        target.write_text('MSG = "Error: old failure ❌"\n', encoding="utf-8")

        diff, error = diff_utils.generate_patch_diff(
            "errors.py",
            'MSG = "Error: old failure ❌"',
            'MSG = "Error: new failure ⚠️"',
        )
        self.assertIsNone(error)
        self.assertIsNotNone(diff)
        self.assertIn('-MSG = "Error: old failure ❌"', diff)
        self.assertIn('+MSG = "Error: new failure ⚠️"', diff)


if __name__ == "__main__":
    unittest.main()
