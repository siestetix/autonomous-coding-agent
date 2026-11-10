"""
Unit Test Suite for logger.py
Tests: Audit logging for Pydantic models, raw strings, and errors.
"""

import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import logger

class TestInteractionLogger(unittest.TestCase):
    """Verifies interaction logging to agent.log."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_file = os.path.join(self.temp_dir.name, "agent.log")

        self.patch_log = patch("logger.LOG_FILE", self.log_file)
        self.patch_log.start()

    def tearDown(self):
        self.patch_log.stop()
        self.temp_dir.cleanup()

    def test_log_interaction_handles_strings_and_models(self):
        """log_interaction should support Pydantic objects, strings, and None without AttributeError."""
        mock_interaction = MagicMock()
        mock_interaction.id = "int_123"
        mock_interaction.model_dump.return_value = {"status": "ok"}
        logger.log_interaction("TEST_EVENT", mock_interaction)

        logger.log_interaction("API_ERROR_400", "Bad request syntax error")
        logger.log_interaction("EMPTY_EVENT", None)

        self.assertTrue(os.path.exists(self.log_file))
        with open(self.log_file, "r", encoding="utf-8") as f:
            log_contents = f.read()
            self.assertIn("int_123", log_contents)
            self.assertIn("Bad request syntax error", log_contents)
            self.assertIn("EMPTY_EVENT", log_contents)


if __name__ == "__main__":
    unittest.main()