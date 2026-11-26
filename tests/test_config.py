"""
Unit Test Suite for config.py
Tests: Path constants, ModelRegistry tiers/overrides, and 3-tier GEMINI_API_KEY
resolution (shell environment -> Linux secret-tool keyring -> .env fallback).
"""

import importlib
import os
import subprocess
import tempfile
import unittest
from dataclasses import FrozenInstanceError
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


class TestModelRegistry(unittest.TestCase):
    """Verifies ModelRegistry defaults, immutability, aliases, and env overrides."""

    def _reload_config_with_env(self, env: dict[str, str]):
        """Reloads config in place under a controlled env (reset in tearDown)."""
        with patch.dict(os.environ, env, clear=True):
            return importlib.reload(config)

    def tearDown(self):
        # Restore in-place module attributes under the real os.environ without spawning secret-tool
        with patch("subprocess.run", side_effect=FileNotFoundError):
            importlib.reload(config)

    def test_default_model_tiers(self):
        """ModelRegistry uses expected Gemini 4 tier defaults when env vars are unset."""
        reloaded = self._reload_config_with_env({"GEMINI_API_KEY": "test_key"})
        self.assertEqual(reloaded.MODELS.BASIC, "gemini-4-hydrogen")
        self.assertEqual(reloaded.MODELS.MEDIUM, "gemini-4-neon")
        self.assertEqual(reloaded.MODELS.ADVANCED, "gemini-4-carbon")
        self.assertEqual(reloaded.MODELS.LIGHTWEIGHT, "gemini-3.5-flash-lite")

    def test_module_singleton_and_aliases_match(self):
        """Module-level model constants must match config.MODELS fields."""
        self.assertIsInstance(config.MODELS, config.ModelRegistry)
        self.assertEqual(config.BASIC_MODEL, config.MODELS.BASIC)
        self.assertEqual(config.MEDIUM_MODEL, config.MODELS.MEDIUM)
        self.assertEqual(config.ADVANCED_MODEL, config.MODELS.ADVANCED)
        self.assertEqual(config.LIGHTWEIGHT_MODEL, config.MODELS.LIGHTWEIGHT)

    def test_model_registry_is_frozen(self):
        """ModelRegistry dataclass must be immutable (frozen=True)."""
        registry = config.ModelRegistry()
        with self.assertRaises(FrozenInstanceError):
            registry.BASIC = "tampered-model"

    def test_env_var_overrides_on_reload(self):
        """Environment variables override each ModelRegistry tier and module alias."""
        reloaded = self._reload_config_with_env({
            "GEMINI_API_KEY": "test_key",
            "BASIC_MODEL": "custom-basic",
            "MEDIUM_MODEL": "custom-medium",
            "ADVANCED_MODEL": "custom-advanced",
            "LIGHT_MODEL": "custom-light",
        })
        self.assertEqual(reloaded.MODELS.BASIC, "custom-basic")
        self.assertEqual(reloaded.MODELS.MEDIUM, "custom-medium")
        self.assertEqual(reloaded.MODELS.ADVANCED, "custom-advanced")
        self.assertEqual(reloaded.MODELS.LIGHTWEIGHT, "custom-light")
        self.assertEqual(reloaded.BASIC_MODEL, "custom-basic")
        self.assertEqual(reloaded.MEDIUM_MODEL, "custom-medium")
        self.assertEqual(reloaded.ADVANCED_MODEL, "custom-advanced")
        self.assertEqual(reloaded.LIGHTWEIGHT_MODEL, "custom-light")

    def test_explicit_constructor_overrides(self):
        """ModelRegistry allows explicit keyword overrides when instantiated directly."""
        custom = config.ModelRegistry(
            BASIC="b-override",
            MEDIUM="m-override",
            ADVANCED="a-override",
            LIGHTWEIGHT="l-override",
        )
        self.assertEqual(custom.BASIC, "b-override")
        self.assertEqual(custom.MEDIUM, "m-override")
        self.assertEqual(custom.ADVANCED, "a-override")
        self.assertEqual(custom.LIGHTWEIGHT, "l-override")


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
