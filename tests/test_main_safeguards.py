"""
Unit Test Suite for main.py Safeguards and Interrupt Handling
Tests: Tier 2 approvals/rejections/feedback, unrecognized tools, structured preview
auto-abort, CircuitBreaker loop & read-budget escalation, and KeyboardInterrupt handling.
"""

import contextlib
import importlib.util
import io
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import cli
import session
import tools

if "google.genai" not in sys.modules and (
    getattr(sys.modules.get("google"), "__spec__", object()) is None
    or importlib.util.find_spec("google") is None
    or importlib.util.find_spec("google.genai") is None
):
    _mock_google = types.ModuleType("google")
    _mock_genai = types.ModuleType("google.genai")
    _mock_genai.Client = MagicMock()
    _mock_google.genai = _mock_genai
    sys.modules.setdefault("google", _mock_google)
    sys.modules.setdefault("google.genai", _mock_genai)

import main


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


class TestToolSafeguardsAndInterrupts(unittest.TestCase):
    """Covers Tier 2 approvals/feedback, preview errors, CircuitBreaker, and KeyboardInterrupt."""

    def test_tier2_approval_executes_tool(self):
        """Tier 2 confirmation 'y' executes the tool handler and returns its output."""
        handler = MagicMock(return_value="written ok")
        write_tool = tools.Tool(name="write_tool", schema={}, handler=handler, requires_approval=True)
        step = _make_step(name="write_tool", arguments={"path": "a.py", "intent": "create file"})

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"write_tool": write_tool}, clear=False),
            patch.object(cli, "build_tool_preview", return_value=cli.ToolPreview("Write a.py", "content")),
            patch("builtins.input", return_value="y"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            result = main.execute_tool_step(step, tools.CircuitBreaker())

        handler.assert_called_once_with(path="a.py", intent="create file")
        self.assertEqual(result, "written ok")

    def test_tier2_rejection_and_custom_feedback(self):
        """Tier 2 'n' declines execution and free-text input returns user instructions."""
        handler = MagicMock(return_value="should not run")
        write_tool = tools.Tool(name="write_tool", schema={}, handler=handler, requires_approval=True)
        step = _make_step(name="write_tool", arguments={"path": "a.py"})

        for user_reply, expected_fragment in [
            ("n", "Execution rejected by user."),
            ("", "Execution rejected by user."),
            ("use patch_file instead", "Execution rejected by user with instructions: 'use patch_file instead'."),
        ]:
            stdout_buf = io.StringIO()
            with (
                patch.dict(tools.TOOL_REGISTRY, {"write_tool": write_tool}, clear=False),
                patch.object(cli, "build_tool_preview", return_value=cli.ToolPreview("Write a.py", "content")),
                patch("builtins.input", return_value=user_reply),
                contextlib.redirect_stdout(stdout_buf),
            ):
                result = main.execute_tool_step(step, tools.CircuitBreaker())

            self.assertIn(expected_fragment, result)
        handler.assert_not_called()

    def test_unrecognized_tool_returns_error(self):
        """Unknown tool name returns a diagnostic error string without raising."""
        step = _make_step(name="nonexistent_tool", arguments={"intent": "test"})
        stdout_buf = io.StringIO()
        with contextlib.redirect_stdout(stdout_buf):
            result = main.execute_tool_step(step, tools.CircuitBreaker())

        self.assertEqual(result, "Error: Unrecognized tool 'nonexistent_tool'.")

    def test_preview_error_auto_aborts_without_prompting(self):
        """Structured preview.error rejects the step automatically without calling input() or handler."""
        handler = MagicMock(return_value="should not run")
        patch_tool = tools.Tool(name="patch_tool", schema={}, handler=handler, requires_approval=True)
        step = _make_step(name="patch_tool", arguments={"path": "missing.py"})

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"patch_tool": patch_tool}, clear=False),
            patch.object(
                cli,
                "build_tool_preview",
                return_value=cli.ToolPreview("", "", error="search_block not found"),
            ),
            patch("builtins.input") as mock_input,
            contextlib.redirect_stdout(stdout_buf),
        ):
            result = main.execute_tool_step(step, tools.CircuitBreaker())

        mock_input.assert_not_called()
        handler.assert_not_called()
        self.assertIn("Execution rejected automatically: search_block not found", result)
        self.assertIn("[PREVIEW VALIDATION FAILED]", stdout_buf.getvalue())

    def test_circuit_breaker_identical_call_loop_trips(self):
        """Consecutive identical calls trip CircuitBreaker on the repeat and skip execution."""
        handler = MagicMock(return_value="dir contents")
        list_tool = tools.Tool(name="list_directory", schema={}, handler=handler, requires_approval=False)
        breaker = tools.CircuitBreaker(max_identical_repeats=2)
        step_1 = _make_step(name="list_directory", arguments={"path": "."})
        step_2 = _make_step(name="list_directory", arguments={"path": "."})

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"list_directory": list_tool}, clear=False),
            contextlib.redirect_stdout(stdout_buf),
        ):
            first_result = main.execute_tool_step(step_1, breaker)
            second_result = main.execute_tool_step(step_2, breaker)

        handler.assert_called_once_with(path=".")
        self.assertEqual(first_result, "dir contents")
        self.assertIn("Circuit breaker tripped:", second_result)
        self.assertIn("[CIRCUIT BREAKER TRIPPED]", stdout_buf.getvalue())

    def test_circuit_breaker_read_budget_escalates_third_read(self):
        """After max_free_reads=2 auto-approved reads, the 3rd read_file escalates to Tier 2 approval."""
        handler = MagicMock(side_effect=["file_1", "file_2", "file_3"])
        read_tool = tools.Tool(name="read_file", schema={}, handler=handler, requires_approval=False)
        breaker = tools.CircuitBreaker(max_free_reads=2)

        steps = [
            _make_step(name="read_file", arguments={"path": "f1.py", "intent": "read 1"}),
            _make_step(name="read_file", arguments={"path": "f2.py", "intent": "read 2"}),
            _make_step(name="read_file", arguments={"path": "f3.py", "intent": "read 3"}),
        ]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"read_file": read_tool}, clear=False),
            patch.object(cli, "build_tool_preview", return_value=cli.ToolPreview("Read f3.py", "f3.py")),
            patch("builtins.input", return_value="n") as mock_input,
            contextlib.redirect_stdout(stdout_buf),
        ):
            r1 = main.execute_tool_step(steps[0], breaker)
            r2 = main.execute_tool_step(steps[1], breaker)
            r3 = main.execute_tool_step(steps[2], breaker)

        self.assertEqual(r1, "file_1")
        self.assertEqual(r2, "file_2")
        self.assertEqual(handler.call_count, 2)
        mock_input.assert_called_once()
        self.assertIn("Execution rejected by user", r3)
        self.assertIn("[CIRCUIT BREAKER: READ BUDGET EXCEEDED]", stdout_buf.getvalue())

    def test_keyboard_interrupt_cancel_continues_and_confirm_exits_and_saves(self):
        """Ctrl+C with 'n' resumes the session loop; Ctrl+C with 'y' saves and terminates."""
        int_1 = _make_interaction("int_saved", steps=[], output_text="First answer")
        mock_client = MagicMock()

        stdout_buf = io.StringIO()
        with (
            patch.object(session, "select_session", return_value=(None, "engineer")),
            patch.object(session, "generate_summary", return_value="Interrupt summary") as mock_summary,
            patch.object(session, "save_session") as mock_save,
            patch.object(cli, "get_user_input", side_effect=["first", "second", "third"]),
            patch.object(
                main,
                "process_turn",
                side_effect=[(int_1, None), KeyboardInterrupt(), KeyboardInterrupt()],
            ),
            patch("builtins.input", side_effect=["n", "y"]),
            contextlib.redirect_stdout(stdout_buf),
        ):
            main.run_agent(client=mock_client)

        out = stdout_buf.getvalue()
        self.assertIn("[OPERATION CANCELLED] Session preserved.", out)
        self.assertIn("Terminating agent.", out)
        mock_summary.assert_called_once_with(mock_client, "int_saved")
        mock_save.assert_called_once_with("int_saved", "Interrupt summary", None, role="engineer")


if __name__ == "__main__":
    unittest.main()
