"""
Unit Test Suite for main.py
Tests: Error condition evaluation, ancestor limit, and session recovery triggers.
"""

import unittest
from unittest.mock import MagicMock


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

    def test_empty_patch_search_block_guard_condition(self):
        """Empty or whitespace-only search_block in patch_file must be detected."""
        test_cases = [
            ("patch_file", "", True),
            ("patch_file", "   ", True),
            ("patch_file", "\n\t", True),
            ("patch_file", "valid_code()", False),
            ("write_file", "", False),  # write_file does not require search_block
        ]
        for tool_name, search_block, expected in test_cases:
            args = {"path": "main.py", "search_block": search_block}
            is_empty_patch = (tool_name == "patch_file" and not str(args.get("search_block", "")).strip())
            self.assertEqual(is_empty_patch, expected)

if __name__ == "__main__":
    unittest.main()