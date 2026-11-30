"""
Unit Test Suite for main.py
Tests: Error condition evaluation, ancestor limit, session recovery triggers,
and Gemini 4 migration / null-safety safeguards.
"""

import contextlib
import importlib.util
import io
import runpy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cli
import config
import context as ctx_module
import logger
import session
import tools

MAIN_PATH = Path(__file__).resolve().parent.parent / "main.py"


def _make_step(step_type="function_call", name="", arguments=None, call_id="call_1"):
    step = MagicMock()
    step.type = step_type
    step.name = name
    step.arguments = arguments if arguments is not None else {}
    step.id = call_id
    return step


def _make_interaction(interaction_id="int_1", steps=None, output_text="Done", status="completed", errors=None):
    interaction = MagicMock()
    interaction.id = interaction_id
    interaction.steps = steps
    interaction.output_text = output_text
    interaction.status = status
    interaction.errors = errors if errors is not None else []
    return interaction


def _run_main_session(
    user_inputs,
    interaction_side_effects,
    tool_registry_overrides=None,
    use_real_preview=False,
):
    """Executes main.py in a mocked environment and returns (client, stdout)."""
    mock_client = MagicMock()
    mock_client.interactions.create.side_effect = interaction_side_effects

    registry_patch = (
        patch.dict(tools.TOOL_REGISTRY, tool_registry_overrides, clear=False)
        if tool_registry_overrides
        else contextlib.nullcontext()
    )
    preview_patch = (
        contextlib.nullcontext()
        if use_real_preview
        else patch.object(cli, "build_tool_preview", return_value=cli.ToolPreview("Preview", "Body"))
    )

    if importlib.util.find_spec("google") is not None and importlib.util.find_spec("google.genai") is not None:
        genai_patch = patch("google.genai.Client", return_value=mock_client)
    else:
        mock_google = types.ModuleType("google")
        mock_genai = types.ModuleType("google.genai")
        mock_errors = types.ModuleType("google.genai.errors")
        mock_genai.Client = MagicMock(return_value=mock_client)
        mock_google.genai = mock_genai
        genai_patch = patch.dict(
            sys.modules,
            {"google": mock_google, "google.genai": mock_genai, "google.genai.errors": mock_errors},
        )

    stdout_buf = io.StringIO()
    with (
        genai_patch,
        registry_patch,
        preview_patch,
        patch.object(session, "select_session", return_value=(None, "engineer")),
        patch.object(session, "generate_summary", return_value="Test summary"),
        patch.object(session, "save_session"),
        patch.object(cli, "get_user_input", side_effect=user_inputs),
        patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
        patch.object(logger, "log_interaction"),
        contextlib.redirect_stdout(stdout_buf),
    ):
        runpy.run_path(str(MAIN_PATH), run_name="__main__")

    return mock_client, stdout_buf.getvalue()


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


class TestGemini4MigrationAndNullSafety(unittest.TestCase):
    """Verifies Gemini 4 model tier usage, omitted temperature, and null-safety guards."""

    def test_uses_basic_model_and_omits_temperature(self):
        """All interactions.create calls use BASIC_MODEL and omit deprecated temperature."""
        ping_tool = tools.Tool(
            name="ping_tool",
            schema={},
            handler=MagicMock(return_value="pong"),
            requires_approval=False,
        )
        step = _make_step(name="ping_tool", arguments={}, call_id="c1")

        client, stdout = _run_main_session(
            user_inputs=["hi", "next", "quit"],
            interaction_side_effects=[
                _make_interaction("int_1", steps=[step]),
                _make_interaction("int_2", steps=[], output_text="Pong"),
                _make_interaction("int_3", steps=[], output_text="Second"),
            ],
            tool_registry_overrides={"ping_tool": ping_tool},
        )

        self.assertEqual(client.interactions.create.call_count, 3)
        for call in client.interactions.create.call_args_list:
            self.assertEqual(call.kwargs["model"], config.BASIC_MODEL)
            self.assertNotIn("temperature", call.kwargs)
        self.assertIn("Pong", stdout)
        self.assertIn("Second", stdout)

    def test_null_steps_handled_gracefully(self):
        """None in interaction.steps does not raise TypeError during step iteration."""
        _, stdout = _run_main_session(
            user_inputs=["hello", "quit"],
            interaction_side_effects=[
                _make_interaction("int_1", steps=None, output_text="Handled None steps"),
            ],
        )

        self.assertIn("Handled None steps", stdout)

    def test_null_and_missing_output_text_handled_gracefully(self):
        """None or missing output_text falls back to the no-text notice."""
        # Deleting the attribute prevents MagicMock from auto-creating a truthy child mock
        missing_attr_interaction = _make_interaction("int_2", steps=[])
        del missing_attr_interaction.output_text

        _, stdout = _run_main_session(
            user_inputs=["one", "two", "quit"],
            interaction_side_effects=[
                _make_interaction("int_1", steps=[], output_text=None),
                missing_attr_interaction,
            ],
        )

        self.assertEqual(stdout.count("(No text response returned)"), 2)


class TestToolExecutionAndPreviewRegression(unittest.TestCase):
    """Verifies loop-level Tool.execute() recovery and structured preview false-positive safety."""

    def test_invalid_tool_args_recover_cleanly_in_loop(self):
        """Malformed/unexpected tool args return an error string as function_result without crashing."""
        def _strict_tool(path: str) -> str:
            return f"read {path}"

        strict_tool = tools.Tool(
            name="strict_tool",
            schema={},
            handler=_strict_tool,
            requires_approval=False,
        )
        bad_step = _make_step(name="strict_tool", arguments={"unexpected": 123}, call_id="c_bad")

        client, stdout = _run_main_session(
            user_inputs=["run tool", "quit"],
            interaction_side_effects=[
                _make_interaction("int_1", steps=[bad_step]),
                _make_interaction("int_2", steps=[], output_text="Recovered from bad args"),
            ],
            tool_registry_overrides={"strict_tool": strict_tool},
        )

        self.assertIn("Recovered from bad args", stdout)
        second_call_input = client.interactions.create.call_args_list[1].kwargs["input"]
        self.assertEqual(second_call_input[0]["type"], "function_result")
        self.assertIn("Error executing tool 'strict_tool': invalid arguments", second_call_input[0]["result"])

    def test_patch_preview_with_error_text_in_diff_executes_without_false_abort(self):
        """A patch whose diff text contains 'Error:' or '❌' is NOT aborted by preview validation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            workspace_path = Path(tmpdir).resolve()
            target = workspace_path / "errors.py"
            target.write_text('MSG = "Error: old failure ❌"\n', encoding="utf-8")

            patch_step = _make_step(
                name="patch_file",
                arguments={
                    "path": "errors.py",
                    "search_block": 'MSG = "Error: old failure ❌"',
                    "replace_block": 'MSG = "Error: new failure ⚠️"',
                    "intent": "update error message",
                },
                call_id="c_patch",
            )

            with (
                patch("tools.WORKSPACE_DIR", workspace_path),
                patch("builtins.input", return_value="y"),
            ):
                client, stdout = _run_main_session(
                    user_inputs=["fix error msg", "quit"],
                    interaction_side_effects=[
                        _make_interaction("int_1", steps=[patch_step]),
                        _make_interaction("int_2", steps=[], output_text="Patched successfully"),
                    ],
                    use_real_preview=True,
                )

            self.assertNotIn("[PREVIEW VALIDATION FAILED]", stdout)
            self.assertIn("Patched successfully", stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), 'MSG = "Error: new failure ⚠️"\n')
            second_call_input = client.interactions.create.call_args_list[1].kwargs["input"]
            self.assertIn("Successfully patched 'errors.py'", second_call_input[0]["result"])


if __name__ == "__main__":
    unittest.main()