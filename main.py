from typing import Any

from google import genai

import cli
import config
import context
import logger
import session
import tools


def classify_api_error(err: Exception, has_chain: bool) -> tuple[int, bool, bool]:
    """Classifies an API exception into (err_code, is_ancestor_limit, is_unresolvable_session)."""
    err_msg = str(err).lower()
    err_code = getattr(err, "code", getattr(err, "status_code", 400))

    # 1. Exact Ancestor Chain Limit: HTTP 400 AND "ancestor" in message
    is_ancestor_limit = (err_code == 400 and "ancestor" in err_msg)

    # 2. Expired, deleted, or invalid session ID: HTTP 404 when attempting to chain
    is_unresolvable_session = (err_code == 404 and has_chain)

    return err_code, is_ancestor_limit, is_unresolvable_session


def handle_failed_interaction(interaction: Any, mid_turn: bool = False) -> None:
    """Prints and logs diagnostic details for a failed interaction."""
    errs = getattr(interaction, "errors", [])
    print(f"\n[INTERACTION FAILED]: {errs}")
    if mid_turn:
        print(
            "[SYSTEM NOTICE] Turn aborted after tool execution; conversation rolled back "
            "to the last completed turn (any approved local changes remain on disk)."
        )
    logger.log_interaction("INTERACTION_FAILED", str(errs))


def execute_tool_step(step: Any, circuit_breaker: tools.CircuitBreaker) -> str:
    """Executes a single function_call step with circuit-breaker, preview, and approval guards."""
    print(f"\n[MODEL REQUESTED TOOL] Name: {step.name}")
    tool = tools.TOOL_REGISTRY.get(step.name)
    tool_args = step.arguments or {}
    intent = tool_args.get("intent") if isinstance(tool_args, dict) else None
    if intent:
        print(f"[INTENT]: {intent}")

    if not tool:
        return f"Error: Unrecognized tool '{step.name}'."

    loop_tripped, loop_reason = circuit_breaker.detect_identical_call_loop(step.name, tool_args)
    if loop_tripped:
        print(f"\n[CIRCUIT BREAKER TRIPPED]: {loop_reason}")
        return (
            f"Circuit breaker tripped: {loop_reason}. "
            "SYSTEM DIRECTIVE: Repetitive tool execution loop detected. "
            "Do not repeat this identical call. Alter your strategy, verify previous results, or ask the user for clarification."
        )

    requires_approval = tool.is_approval_required(tool_args)
    escalate_read, escalate_reason = (False, "")
    if not requires_approval:
        escalate_read, escalate_reason = circuit_breaker.should_escalate_read(step.name)

    if requires_approval or escalate_read:
        if escalate_read:
            print(f"\n{'!' * 50}\n[CIRCUIT BREAKER: READ BUDGET EXCEEDED]\n{escalate_reason}\n{'!' * 50}")

        # 1. Format and render visual preview (delegated to cli.py)
        preview = cli.build_tool_preview(step.name, tool_args)

        # Early-abort guard: structured preview validation (avoids diff-text false positives)
        # auto-reject without prompting the user for an action that is guaranteed to fail!
        if preview.error:
            print(f"\n{'=' * 50}\n[PREVIEW VALIDATION FAILED]: {step.name}\n{'-' * 50}\n{preview.error}\n{'-' * 50}")
            return (
                f"Execution rejected automatically: {preview.error}. "
                "SYSTEM DIRECTIVE: The proposed action cannot be applied as specified. "
                "Verify the target file, exact lines, whitespace, and indentation using read_file, then call the tool again."
            )

        if preview.title and preview.body:
            print(f"\n{'=' * 50}\n{preview.title}\n{'-' * 50}\n{preview.body}\n{'-' * 50}")
        else:
            print(f"\n[APPROVAL REQUIRED] Tool: {step.name}")
            print(f"Arguments: {tool_args}")

        # 2. Universal approval & feedback prompt
        prompt_msg = f"Approve execution of {step.name}? [y = approve, n = reject, or type instructions]: "
        user_decision = input(prompt_msg).strip()

        # 3. Decision handling
        if user_decision.lower() in ["y", "yes"]:
            result = tool.execute(tool_args)
            circuit_breaker.record_execution(step.name)
            return result
        if user_decision.lower() in ["n", "no", ""]:
            print(f"[EXECUTION REJECTED BY USER]: {step.name}")
            return (
                f"Execution rejected by user. "
                f"SYSTEM DIRECTIVE: The user declined running {step.name}. "
                "Acknowledge this, ask how to proceed, or suggest an alternative approach."
            )

        feedback = user_decision
        print(f"\n[REJECTED WITH INSTRUCTIONS]: {feedback}")
        return (
            f"Execution rejected by user with instructions: '{feedback}'. "
            f"SYSTEM DIRECTIVE: Do not run the rejected {step.name}. Revise your approach "
            "strictly following the user's instructions above and call the tool again."
        )

    # Tier 1: Auto-approved tools (read_file, list_directory)
    print(f"[AUTO-EXECUTE] Running {step.name}({tool_args})...")
    result = tool.execute(tool_args)
    circuit_breaker.record_execution(step.name)
    return result


def create_model_interaction(
    client: Any,
    input_data: Any,
    active_role: str | None = None,
    previous_interaction_id: str | None = None,
) -> Any:
    """Creates a model interaction with all required interaction-scoped parameters."""
    create_kwargs: dict[str, Any] = {
        "model": config.BASIC_MODEL,
        "tools": tools.get_tool_schemas(),
        "input": input_data,
    }
    if active_role is not None:
        create_kwargs["system_instruction"] = context.load_context(active_role)
    if previous_interaction_id is not None:
        create_kwargs["previous_interaction_id"] = previous_interaction_id
    return client.interactions.create(**create_kwargs)


def run_tool_loop(
    client: Any,
    turn_interaction: Any,
    circuit_breaker: tools.CircuitBreaker,
    active_role: str | None = None,
) -> Any | None:
    """Processes all function_call steps in batched sequential order until a text turn finishes.

    Returns the final completed interaction, or None if a tool-result interaction reports status == 'failed'.
    """
    current_interaction = turn_interaction

    while True:
        function_results = []
        for step in (current_interaction.steps or []):
            if getattr(step, "type", None) == "function_call":
                result = execute_tool_step(step, circuit_breaker)
                print(f"[TOOL RESULT]:\n{result}")
                function_results.append({
                    "type": "function_result",
                    "name": step.name,
                    "call_id": step.id,
                    "result": result
                })

        if not function_results:
            return current_interaction

        next_interaction = create_model_interaction(
            client=client,
            input_data=function_results,
            active_role=active_role,
            previous_interaction_id=current_interaction.id,
        )

        logger.log_interaction("TOOL_RESULT_INTERACTION", next_interaction)

        if getattr(next_interaction, "status", None) == "failed":
            handle_failed_interaction(next_interaction, mid_turn=True)
            return None

        current_interaction = next_interaction


def complete_interaction_turn(
    client: Any, 
    turn_interaction: Any, 
    circuit_breaker: tools.CircuitBreaker,
    active_role: str | None = None
) -> Any | None:
    """Validates an interaction, executes any tool calls, and prints the agent response.

    Returns the final completed interaction, or None if any interaction in the turn failed.
    """
    if getattr(turn_interaction, "status", None) == "failed":
        handle_failed_interaction(turn_interaction)
        return None

    final_interaction = run_tool_loop(client, turn_interaction, circuit_breaker, active_role=active_role)
    if final_interaction is None:
        return None

    if getattr(final_interaction, "output_text", None):
        print(f"\n[AGENT]:\n{final_interaction.output_text}")
    else:
        print("\n[AGENT]: (No text response returned)")

    return final_interaction


def create_user_interaction(
    client: Any,
    user_prompt: str,
    interaction: Any | None,
    resumed_session_id: str | None,
    active_role: str,
) -> Any:
    """Creates the initial, resumed, or continued interaction for a user prompt and logs it."""
    if interaction is None:
        if resumed_session_id:
            previous_id = resumed_session_id
            event_name = "RESUMED_SESSION_START"
        else:
            previous_id = None
            event_name = "NEW_SESSION_START"
    else:
        previous_id = interaction.id
        event_name = "USER_INTERACTION"

    turn_interaction = create_model_interaction(
        client=client,
        input_data=user_prompt,
        active_role=active_role,
        previous_interaction_id=previous_id,
    )

    logger.log_interaction(event_name, turn_interaction)
    return turn_interaction


def process_turn(
    client: Any,
    user_prompt: str,
    interaction: Any | None,
    resumed_session_id: str | None,
    active_role: str,
    circuit_breaker: tools.CircuitBreaker,
) -> tuple[Any | None, str | None]:
    """Processes one user turn with ancestor/session-expiration recovery and safe state commit.

    Returns the updated (interaction, resumed_session_id) pair.
    """
    circuit_breaker.reset()

    try:
        turn_interaction = create_user_interaction(
            client, user_prompt, interaction, resumed_session_id, active_role
        )
        final_interaction = complete_interaction_turn(
            client, turn_interaction, circuit_breaker, active_role=active_role
        )
        if final_interaction is None:
            return interaction, resumed_session_id
        return final_interaction, None

    except Exception as e:
        has_chain = bool(resumed_session_id or interaction is not None)
        err_code, is_ancestor_limit, is_unresolvable_session = classify_api_error(e, has_chain)

        if is_ancestor_limit or is_unresolvable_session:
            if is_ancestor_limit:
                print(
                    "\n[SYSTEM NOTICE] Conversation depth limit reached (~25-30 turns). "
                    "Starting fresh interaction with active role context..."
                )
                event_name = "ANCESTOR_CHAIN_RESET_RECOVERY"
            else:
                print(
                    "\n[SYSTEM NOTICE] Previous session ID was not found or has expired on the server. "
                    "Starting fresh interaction with active role context..."
                )
                event_name = "SESSION_EXPIRED_RECOVERY"

            # Clear dead chain pointers immediately so a failed recovery won't re-trigger the dead ID
            interaction = None
            resumed_session_id = None

            # Create fresh interaction turn without previous_interaction_id
            # Note: session_record_id is preserved by caller so sessions.json updates correctly on exit
            recovered_interaction = create_model_interaction(
                client=client,
                input_data=user_prompt,
                active_role=active_role,
            )
            logger.log_interaction(event_name, recovered_interaction)

            final_interaction = complete_interaction_turn(
                client, recovered_interaction, circuit_breaker, active_role=active_role
            )
            if final_interaction is None:
                return None, None
            return final_interaction, None

        # Shields against malformed_tool_call, 429 quota, 500/503 outages, network drops
        print(f"\n[API ERROR {err_code}] {e}")
        print("[SYSTEM NOTICE] Request failed. Session retained; please re-enter prompt or check connection.")
        logger.log_interaction(f"API_ERROR_{err_code}", str(e))
        return interaction, resumed_session_id


def save_current_session(
    client: Any,
    interaction: Any | None,
    session_record_id: str | None,
    active_role: str,
) -> None:
    """Summarizes and persists the active completed interaction if one exists."""
    if interaction is not None:
        print("\nGenerating session summary...")
        summary = session.generate_summary(client, interaction.id)
        session.save_session(interaction.id, summary, session_record_id, role=active_role)
        print(f"Session saved: {summary}")


def run_agent(client: Any | None = None) -> None:
    """Runs the interactive CLI agent loop."""
    if client is None:
        client = genai.Client()

    print("Initiating local execution agent... (Type 'exit' or 'quit' to close)")

    resumed_session_id, active_role = session.select_session()
    session_record_id = resumed_session_id  # Tracks the persistent row in sessions.json
    interaction = None
    circuit_breaker = tools.CircuitBreaker()

    # Outer loop for continuous user input
    while True:
        user_prompt = cli.get_user_input()

        if user_prompt.strip().lower() in ["exit", "quit"]:
            save_current_session(client, interaction, session_record_id, active_role)
            print("Terminating agent.")
            break

        if not user_prompt.strip():
            continue

        try:
            interaction, resumed_session_id = process_turn(
                client=client,
                user_prompt=user_prompt,
                interaction=interaction,
                resumed_session_id=resumed_session_id,
                active_role=active_role,
                circuit_breaker=circuit_breaker,
            )
        except KeyboardInterrupt:
            print("\n\n[Ctrl+C DETECTED DURING EXECUTION] (Use Ctrl+Shift+C to copy)")
            try:
                confirm = input("Interrupt operation and exit? [y/N]: ").strip().lower()
                if confirm in ["y", "yes"]:
                    save_current_session(client, interaction, session_record_id, active_role)
                    print("Terminating agent.")
                    break
                print("[OPERATION CANCELLED] Session preserved. Enter your next prompt:")
                continue
            except (KeyboardInterrupt, EOFError):
                print("\nExiting agent.")
                break


if __name__ == "__main__":
    run_agent()
