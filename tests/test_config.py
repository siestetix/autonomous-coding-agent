"""
Unit Test Suite for config.py
Tests: Path constants and 3-tier GEMINI_API_KEY resolution
(shell environment -> Linux secret-tool keyring -> .env fallback).
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import config


class TestConfigPathConstants(unittest.TestCase):
    """Verifies that all path constants are resolved Path objects."""

    def test_paths_are_path_instances(self):
        """Path constants must be pathlib.Path instances."""
        self.assertIsInstance(config.BASE_DIR, Path)
        self.assertIsInstance(config.WORKSPACE_DIR, Path)
        self.assertIsInstance(config.SESSIONS_FILE, Path)
        self.assertIsInstance(config.LOG_FILE, Path)
        self.assertIsInstance(config.CONTEXT_DIR, Path)
        self.assertIsInstance(config.JOURNAL_DIR, Path)

    def test_workspace_get_and_set(self):
        """Verifies dynamic workspace resolution and path updates."""
        original = config.get_workspace_dir()
        self.addCleanup(config.set_workspace_dir, original)

        custom_path = Path("/tmp/custom_project")
        updated = config.set_workspace_dir(custom_path)
        self.assertEqual(updated, custom_path.resolve())
        self.assertEqual(config.WORKSPACE_DIR, custom_path.resolve())
        self.assertEqual(config.CONTEXT_DIR, custom_path.resolve() / "context")
        self.assertEqual(config.JOURNAL_DIR, custom_path.resolve() / "context" / "journal")


class TestKeyringAndEnvResolution(unittest.TestCase):
    """Verifies the 3-tier credential resolution chain."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.patch_base = patch("config.BASE_DIR", Path(self.temp_dir.name))
        self.patch_base.start()

    def tearDown(self):
        self.patch_base.stop()
        self.temp_dir.cleanup()

    @patch.dict(os.environ, {"GEMINI_API_KEY": "existing_shell_key"}, clear=True)
    def test_existing_environ_takes_precedence(self):
        """If GEMINI_API_KEY is already exported in the shell, do not touch it."""
        config._resolve_gemini_api_key()
        self.assertEqual(os.environ.get("GEMINI_API_KEY"), "existing_shell_key")

    @patch.dict(os.environ, {}, clear=True)
    @patch("subprocess.run")
    def test_keyring_lookup_success(self, mock_run):
        """Resolves key from secret-tool when not present in shell."""
        mock_run.return_value = MagicMock(returncode=0, stdout="keyring_secret_abc\n")
        config._resolve_gemini_api_key()
        self.assertEqual(os.environ.get("GEMINI_API_KEY"), "keyring_secret_abc")

    @patch.dict(os.environ, {}, clear=True)
    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_env_file_fallback_when_keyring_unavailable(self, mock_run):
        """Falls back to parsing .env file if secret-tool is unavailable."""
        env_path = Path(self.temp_dir.name) / ".env"
        env_path.write_text("GEMINI_API_KEY='fallback_file_key'\n", encoding="utf-8")

        config._resolve_gemini_api_key()
        self.assertEqual(os.environ.get("GEMINI_API_KEY"), "fallback_file_key")


if __name__ == "__main__":
    unittest.main()
