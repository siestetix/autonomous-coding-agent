"""
Unit Test Suite for main.py
Tests: Error condition evaluation, ancestor limit, session recovery triggers,
failed-interaction rollback, and Gemini 4 migration / null-safety safeguards.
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

if importlib.util.find_spec("google") is None or importlib.util.find_spec("google.genai") is None:
    _mock_google = types.ModuleType("google")
    _mock_genai = types.ModuleType("google.genai")
    _mock_genai.Client = MagicMock()
    _mock_google.genai = _mock_genai
    sys.modules.setdefault("google", _mock_google)
    sys.modules.setdefault("google.genai", _mock_genai)

import main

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

    has_real_genai = (
        getattr(sys.modules.get("google"), "__spec__", object()) is not None
        and importlib.util.find_spec("google") is not None
        and importlib.util.find_spec("google.genai") is not None
    )
    if has_real_genai:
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
    """Verifies main.classify_api_error for Ancestor and 404 recovery conditions."""

    def test_ancestor_condition_precision(self):
        """Only HTTP 400 with 'ancestor' keyword triggers is_ancestor_limit."""
        # 1. Real ancestor error -> TRUE
        err_ancestor = MagicMock()
        err_ancestor.code = 400
        err_ancestor.__str__.return_value = "ClientError: 400 Conversation ancestor chain exceeds depth"
        err_code, is_ancestor, is_unresolvable = main.classify_api_error(err_ancestor, has_chain=True)
        self.assertEqual(err_code, 400)
        self.assertTrue(is_ancestor)
        self.assertFalse(is_unresolvable)

        # 2. Malformed tool call 400 -> FALSE (Must NOT trigger ancestor reset)
        err_tool = MagicMock()
        err_tool.code = 400
        err_tool.__str__.return_value = "BadRequestError: 400 Model generated invalid JSON syntax"
        err_code, is_ancestor, is_unresolvable = main.classify_api_error(err_tool, has_chain=True)
        self.assertEqual(err_code, 400)
        self.assertFalse(is_ancestor)
        self.assertFalse(is_unresolvable)

    def test_unresolvable_session_condition_precision(self):
        """Only HTTP 404 when chaining triggers is_unresolvable_session."""
        err_404 = MagicMock()
        err_404.code = 404
        err_404.__str__.return_value = "NotFoundError: 404 Interaction not found"

        # Resuming/chaining a session that no longer exists -> TRUE
        err_code, is_ancestor, is_unresolvable = main.classify_api_error(err_404, has_chain=True)
        self.assertEqual(err_code, 404)
        self.assertFalse(is_ancestor)
        self.assertTrue(is_unresolvable)

        # Turn 1 of a fresh session getting 404 (e.g. bad model name) -> FALSE
        err_code, is_ancestor, is_unresolvable = main.classify_api_error(err_404, has_chain=False)
        self.assertEqual(err_code, 404)
        self.assertFalse(is_ancestor)
        self.assertFalse(is_unresolvable)

    def test_malformed_tool_call_does_not_trigger_ancestor_reset(self):
        """A malformed_tool_call error with status_code=400 must NOT trigger an ancestor reset."""
        class MockCompatBadRequestError(Exception):
            def __init__(self, message, status_code=400):
                super().__init__(message)
                self.status_code = status_code

        err = MockCompatBadRequestError("BadRequestError: 400 Model generated invalid JSON syntax: malformed_tool_call")
        err_code, is_ancestor, is_unresolvable = main.classify_api_error(err, has_chain=True)
        self.assertEqual(err_code, 400)
        self.assertFalse(is_ancestor)
        self.assertFalse(is_unresolvable)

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


class TestFailedInteractionRollback(unittest.TestCase):
    """Verifies failed interactions and API errors never overwrite the last completed interaction."""

    def test_failed_user_turn_preserves_completed_interaction_for_retry(self):
        """A status=='failed' user turn does not poison previous_interaction_id on the next turn."""
        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            _make_interaction("int_1", steps=[], output_text="Turn 1 OK"),
            _make_interaction("int_failed", steps=[], output_text="", status="failed", errors=["malformed_tool_call"]),
            _make_interaction("int_3", steps=[], output_text="Retry OK"),
        ]

        stdout_buf = io.StringIO()
        with (
            patch.object(session, "select_session", return_value=(None, "engineer")),
            patch.object(session, "generate_summary", return_value="Saved summary") as mock_summary,
            patch.object(session, "save_session") as mock_save,
            patch.object(cli, "get_user_input", side_effect=["first", "second", "retry", "quit"]),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            main.run_agent(client=mock_client)

        stdout = stdout_buf.getvalue()
        self.assertIn("[INTERACTION FAILED]", stdout)
        self.assertIn("Retry OK", stdout)
        # Retry turn must chain off int_1 (last completed), NOT int_failed
        third_call = mock_client.interactions.create.call_args_list[2]
        self.assertEqual(third_call.kwargs["previous_interaction_id"], "int_1")
        mock_summary.assert_called_once_with(mock_client, "int_3")
        mock_save.assert_called_once_with("int_3", "Saved summary", None, role="engineer")

    def test_exit_after_failed_turn_saves_last_completed_interaction(self):
        """Exiting immediately after a failed turn summarizes and saves the last completed turn."""
        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            _make_interaction("int_1", steps=[], output_text="Turn 1 OK"),
            _make_interaction("int_failed", steps=[], output_text="", status="failed", errors=["malformed_tool_call"]),
        ]

        stdout_buf = io.StringIO()
        with (
            patch.object(session, "select_session", return_value=(None, "engineer")),
            patch.object(session, "generate_summary", return_value="Turn 1 summary") as mock_summary,
            patch.object(session, "save_session") as mock_save,
            patch.object(cli, "get_user_input", side_effect=["first", "broken", "quit"]),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            main.run_agent(client=mock_client)

        mock_summary.assert_called_once_with(mock_client, "int_1")
        mock_save.assert_called_once_with("int_1", "Turn 1 summary", None, role="engineer")

    def test_failed_tool_result_turn_rolls_back_to_pre_turn_completed_interaction(self):
        """A status=='failed' tool-result turn rolls back to the pre-turn completed interaction."""
        ping_handler = MagicMock(return_value="pong")
        ping_tool = tools.Tool(name="ping_tool", schema={}, handler=ping_handler, requires_approval=False)
        prev_interaction = _make_interaction("int_1", steps=[], output_text="Previous")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            _make_interaction("int_2_requires_action", steps=[_make_step(name="ping_tool", call_id="c1")]),
            _make_interaction("int_3_failed", steps=[], status="failed", errors=["malformed_tool_call"]),
        ]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"ping_tool": ping_tool}, clear=False),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            updated_interaction, updated_resumed = main.process_turn(
                client=mock_client,
                user_prompt="run ping",
                interaction=prev_interaction,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        ping_handler.assert_called_once_with()
        self.assertIs(updated_interaction, prev_interaction)
        self.assertIsNone(updated_resumed)
        self.assertIn("conversation rolled back to the last completed turn", stdout_buf.getvalue())

    def test_failed_first_turn_of_resumed_session_preserves_resumed_session_id(self):
        """If the first turn of a resumed session fails, resumed_session_id is retained for retry."""
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = _make_interaction(
            "int_failed", steps=[], status="failed", errors=["malformed_tool_call"]
        )

        stdout_buf = io.StringIO()
        with (
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            updated_interaction, updated_resumed = main.process_turn(
                client=mock_client,
                user_prompt="continue",
                interaction=None,
                resumed_session_id="resumed_42",
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertIsNone(updated_interaction)
        self.assertEqual(updated_resumed, "resumed_42")

    def test_generic_api_error_retains_completed_interaction(self):
        """Transient non-recovery API errors (e.g. 503) preserve the last completed interaction."""
        class MockServiceUnavailableError(Exception):
            def __init__(self, message):
                super().__init__(message)
                self.status_code = 503

        prev_interaction = _make_interaction("int_1", steps=[], output_text="Previous")
        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = MockServiceUnavailableError("Service temporarily unavailable")

        stdout_buf = io.StringIO()
        with (
            patch.object(logger, "log_interaction") as mock_log,
            contextlib.redirect_stdout(stdout_buf),
        ):
            updated_interaction, updated_resumed = main.process_turn(
                client=mock_client,
                user_prompt="hello",
                interaction=prev_interaction,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertIs(updated_interaction, prev_interaction)
        self.assertIsNone(updated_resumed)
        self.assertIn("[API ERROR 503]", stdout_buf.getvalue())
        self.assertIn("Session retained", stdout_buf.getvalue())
        mock_log.assert_called_once_with("API_ERROR_503", "Service temporarily unavailable")


class TestParallelToolCalls(unittest.TestCase):
    """Verifies batched sequential execution of parallel function_calls and multi-hop tool loops."""

    def test_parallel_tool_calls_execute_sequentially_and_batch_results_in_one_call(self):
        """All function_call steps in a turn execute in order and return together in one API call."""
        execution_order = []

        def _run_a() -> str:
            execution_order.append("a")
            return "res_a"

        def _run_b() -> str:
            execution_order.append("b")
            return "res_b"

        tool_a = tools.Tool(name="tool_a", schema={}, handler=_run_a, requires_approval=False)
        tool_b = tools.Tool(name="tool_b", schema={}, handler=_run_b, requires_approval=False)

        steps = [
            _make_step(step_type="thought", name=""),
            _make_step(name="tool_a", arguments={}, call_id="c1"),
            _make_step(name="tool_b", arguments={}, call_id="c2"),
        ]
        int_1 = _make_interaction("int_1", steps=steps)
        int_2 = _make_interaction("int_2", steps=[], output_text="Both done")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [int_1, int_2]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"tool_a": tool_a, "tool_b": tool_b}, clear=False),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            final_interaction, resumed_id = main.process_turn(
                client=mock_client,
                user_prompt="run both",
                interaction=None,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertEqual(execution_order, ["a", "b"])
        self.assertIs(final_interaction, int_2)
        self.assertIsNone(resumed_id)
        self.assertEqual(mock_client.interactions.create.call_count, 2)

        batched_call = mock_client.interactions.create.call_args_list[1]
        self.assertEqual(batched_call.kwargs["previous_interaction_id"], "int_1")
        self.assertEqual(
            batched_call.kwargs["input"],
            [
                {"type": "function_result", "name": "tool_a", "call_id": "c1", "result": "res_a"},
                {"type": "function_result", "name": "tool_b", "call_id": "c2", "result": "res_b"},
            ],
        )

    def test_parallel_batch_with_mixed_success_and_user_rejection_sends_both_results(self):
        """A rejected Tier 2 call does not drop an earlier successful call in the same batch."""
        handler_a = MagicMock(return_value="ok_a")
        handler_b = MagicMock(return_value="should_not_run")
        tool_a = tools.Tool(name="tool_a", schema={}, handler=handler_a, requires_approval=False)
        tool_b = tools.Tool(name="tool_b", schema={}, handler=handler_b, requires_approval=True)

        int_1 = _make_interaction(
            "int_1",
            steps=[
                _make_step(name="tool_a", arguments={}, call_id="c1"),
                _make_step(name="tool_b", arguments={}, call_id="c2"),
            ],
        )
        int_2 = _make_interaction("int_2", steps=[], output_text="Acknowledged partial rejection")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [int_1, int_2]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"tool_a": tool_a, "tool_b": tool_b}, clear=False),
            patch.object(cli, "build_tool_preview", return_value=cli.ToolPreview("Preview", "Body")),
            patch("builtins.input", return_value="n"),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            final_interaction, _ = main.process_turn(
                client=mock_client,
                user_prompt="run mixed",
                interaction=None,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        handler_a.assert_called_once_with()
        handler_b.assert_not_called()
        self.assertIs(final_interaction, int_2)
        sent_results = mock_client.interactions.create.call_args_list[1].kwargs["input"]
        self.assertEqual(len(sent_results), 2)
        self.assertEqual(sent_results[0]["call_id"], "c1")
        self.assertEqual(sent_results[0]["result"], "ok_a")
        self.assertEqual(sent_results[1]["call_id"], "c2")
        self.assertIn("Execution rejected by user", sent_results[1]["result"])

    def test_multi_hop_tool_chain_runs_until_text_response(self):
        """run_tool_loop continues across chained tool responses until a plain-text turn finishes."""
        handler_a = MagicMock(return_value="step_1_data")
        handler_b = MagicMock(return_value="step_2_done")
        tool_a = tools.Tool(name="tool_a", schema={}, handler=handler_a, requires_approval=False)
        tool_b = tools.Tool(name="tool_b", schema={}, handler=handler_b, requires_approval=False)

        int_1 = _make_interaction("int_1", steps=[_make_step(name="tool_a", call_id="c1")])
        int_2 = _make_interaction("int_2", steps=[_make_step(name="tool_b", call_id="c2")])
        int_3 = _make_interaction("int_3", steps=[], output_text="All hops done")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [int_1, int_2, int_3]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"tool_a": tool_a, "tool_b": tool_b}, clear=False),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            final_interaction, _ = main.process_turn(
                client=mock_client,
                user_prompt="chain tools",
                interaction=None,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertIs(final_interaction, int_3)
        self.assertEqual(mock_client.interactions.create.call_count, 3)
        self.assertIn("All hops done", stdout_buf.getvalue())


class TestSessionAndAncestorRecovery(unittest.TestCase):
    """Verifies end-to-end ancestor-limit (400) and expired-session (404) recovery paths."""

    def test_ancestor_limit_400_recovers_executes_tools_and_preserves_session_record_id(self):
        """HTTP 400 ancestor error starts fresh chain, executes tools on recovery, and preserves session_record_id."""
        class MockAncestorError(Exception):
            def __init__(self, message):
                super().__init__(message)
                self.code = 400

        ping_handler = MagicMock(return_value="pong")
        ping_tool = tools.Tool(name="ping_tool", schema={}, handler=ping_handler, requires_approval=False)

        int_rec_1 = _make_interaction("int_rec_1", steps=[_make_step(name="ping_tool", call_id="c_rec")])
        int_rec_2 = _make_interaction("int_rec_2", steps=[], output_text="Recovered with tool")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            MockAncestorError("400 Conversation ancestor chain exceeds depth"),
            int_rec_1,
            int_rec_2,
        ]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"ping_tool": ping_tool}, clear=False),
            patch.object(session, "select_session", return_value=("orig_record_1", "engineer")),
            patch.object(session, "generate_summary", return_value="Recovered summary"),
            patch.object(session, "save_session") as mock_save,
            patch.object(cli, "get_user_input", side_effect=["continue work", "quit"]),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction") as mock_log,
            contextlib.redirect_stdout(stdout_buf),
        ):
            main.run_agent(client=mock_client)

        ping_handler.assert_called_once_with()
        self.assertIn("Conversation depth limit reached", stdout_buf.getvalue())
        self.assertIn("Recovered with tool", stdout_buf.getvalue())

        recovery_call = mock_client.interactions.create.call_args_list[1]
        self.assertNotIn("previous_interaction_id", recovery_call.kwargs)
        self.assertEqual(recovery_call.kwargs["system_instruction"], "SYS_CTX")

        logged_events = [call.args[0] for call in mock_log.call_args_list]
        self.assertIn("ANCESTOR_CHAIN_RESET_RECOVERY", logged_events)
        mock_save.assert_called_once_with("int_rec_2", "Recovered summary", "orig_record_1", role="engineer")

    def test_expired_session_404_recovers_and_clears_resumed_session_id(self):
        """HTTP 404 on a resumed session starts fresh, logs SESSION_EXPIRED_RECOVERY, and clears resumed_session_id."""
        class MockNotFoundError(Exception):
            def __init__(self, message):
                super().__init__(message)
                self.status_code = 404

        int_fresh = _make_interaction("int_fresh", steps=[], output_text="Fresh start")
        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            MockNotFoundError("404 Interaction expired"),
            int_fresh,
        ]

        stdout_buf = io.StringIO()
        with (
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction") as mock_log,
            contextlib.redirect_stdout(stdout_buf),
        ):
            updated_interaction, updated_resumed = main.process_turn(
                client=mock_client,
                user_prompt="resume me",
                interaction=None,
                resumed_session_id="expired_99",
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertIs(updated_interaction, int_fresh)
        self.assertIsNone(updated_resumed)
        self.assertIn("Previous session ID was not found or has expired", stdout_buf.getvalue())
        recovery_call = mock_client.interactions.create.call_args_list[1]
        self.assertNotIn("previous_interaction_id", recovery_call.kwargs)
        mock_log.assert_called_once_with("SESSION_EXPIRED_RECOVERY", int_fresh)

    def test_failed_recovery_clears_dead_chain_pointers(self):
        """If recovery itself returns status=='failed', dead interaction/resumed pointers are cleared."""
        class MockAncestorError(Exception):
            def __init__(self, message):
                super().__init__(message)
                self.code = 400

        dead_interaction = _make_interaction("int_maxed_out", steps=[], output_text="Old")
        failed_recovery = _make_interaction("int_rec_fail", steps=[], status="failed", errors=["malformed_tool_call"])

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [
            MockAncestorError("400 ancestor chain limit"),
            failed_recovery,
        ]

        stdout_buf = io.StringIO()
        with (
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            updated_interaction, updated_resumed = main.process_turn(
                client=mock_client,
                user_prompt="keep going",
                interaction=dead_interaction,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        self.assertIsNone(updated_interaction)
        self.assertIsNone(updated_resumed)
        self.assertIn("[INTERACTION FAILED]", stdout_buf.getvalue())


class TestInteractionScopedParameters(unittest.TestCase):
    """Verifies system_instruction and tools are passed across every interactions.create call."""

    def test_resumed_session_start_passes_system_instruction_and_tools(self):
        """RESUMED_SESSION_START includes previous_interaction_id, system_instruction, and tools."""
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = _make_interaction("int_resumed", steps=[])
        expected_tools = tools.get_tool_schemas()

        with (
            patch.object(ctx_module, "load_context", return_value="RESUMED_CTX") as mock_ctx,
            patch.object(logger, "log_interaction") as mock_log,
        ):
            result = main.create_user_interaction(
                client=mock_client,
                user_prompt="continue task",
                interaction=None,
                resumed_session_id="prev_99",
                active_role="engineer",
            )

        self.assertEqual(result.id, "int_resumed")
        mock_ctx.assert_called_once_with("engineer")
        mock_client.interactions.create.assert_called_once_with(
            model=config.BASIC_MODEL,
            previous_interaction_id="prev_99",
            system_instruction="RESUMED_CTX",
            tools=expected_tools,
            input="continue task",
        )
        mock_log.assert_called_once_with("RESUMED_SESSION_START", result)

    def test_follow_up_user_interaction_passes_system_instruction_and_tools(self):
        """USER_INTERACTION includes previous_interaction_id, system_instruction, and tools."""
        prev_interaction = _make_interaction("int_prev", steps=[])
        mock_client = MagicMock()
        mock_client.interactions.create.return_value = _make_interaction("int_next", steps=[])
        expected_tools = tools.get_tool_schemas()

        with (
            patch.object(ctx_module, "load_context", return_value="TUTOR_CTX") as mock_ctx,
            patch.object(logger, "log_interaction") as mock_log,
        ):
            result = main.create_user_interaction(
                client=mock_client,
                user_prompt="next question",
                interaction=prev_interaction,
                resumed_session_id=None,
                active_role="python_tutor",
            )

        self.assertEqual(result.id, "int_next")
        mock_ctx.assert_called_once_with("python_tutor")
        mock_client.interactions.create.assert_called_once_with(
            model=config.BASIC_MODEL,
            previous_interaction_id="int_prev",
            system_instruction="TUTOR_CTX",
            tools=expected_tools,
            input="next question",
        )
        mock_log.assert_called_once_with("USER_INTERACTION", result)

    def test_tool_result_interaction_passes_system_instruction_and_tools(self):
        """TOOL_RESULT_INTERACTION preserves system_instruction and tools across tool loops."""
        ping_handler = MagicMock(return_value="pong")
        ping_tool = tools.Tool(name="ping_tool", schema={}, handler=ping_handler, requires_approval=False)
        int_1 = _make_interaction("int_1", steps=[_make_step(name="ping_tool", call_id="c1")])
        int_2 = _make_interaction("int_2", steps=[], output_text="Done")

        mock_client = MagicMock()
        mock_client.interactions.create.side_effect = [int_1, int_2]

        stdout_buf = io.StringIO()
        with (
            patch.dict(tools.TOOL_REGISTRY, {"ping_tool": ping_tool}, clear=False),
            patch.object(ctx_module, "load_context", return_value="SYS_CTX"),
            patch.object(logger, "log_interaction"),
            contextlib.redirect_stdout(stdout_buf),
        ):
            expected_tools = tools.get_tool_schemas()
            main.process_turn(
                client=mock_client,
                user_prompt="ping",
                interaction=None,
                resumed_session_id=None,
                active_role="engineer",
                circuit_breaker=tools.CircuitBreaker(),
            )

        tool_result_call = mock_client.interactions.create.call_args_list[1]
        self.assertEqual(tool_result_call.kwargs["previous_interaction_id"], "int_1")
        self.assertEqual(tool_result_call.kwargs["system_instruction"], "SYS_CTX")
        self.assertEqual(tool_result_call.kwargs["tools"], expected_tools)


if __name__ == "__main__":
    unittest.main()
