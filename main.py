from google import genai
from google.genai import errors
from config import BASE_DIR
from tools import TOOL_REGISTRY, get_tool_schemas, CircuitBreaker
from logger import log_interaction
from session import generate_summary, save_session, select_session
from context import load_context
from cli import build_tool_preview, get_user_input
from config import BASIC_MODEL

if __name__ == "__main__":
    client = genai.Client()
    print("Initiating local execution agent... (Type 'exit' or 'quit' to close)")

    resumed_session_id, active_role = select_session()
    session_record_id = resumed_session_id  # Tracks the persistent row in sessions.json
    interaction = None
    circuit_breaker = CircuitBreaker()

    # Outer loop for continous user input
    while True:
        user_prompt = get_user_input()

        if user_prompt.strip().lower() in ['exit', 'quit']:
            if interaction is not None:
                print("\nGenerating session summary...")
                summary = generate_summary(client, interaction.id)
                save_session(interaction.id, summary, session_record_id, role=active_role)
                print(f"Session saved: {summary}")
            print("Terminating agent.")
            break

        if not user_prompt.strip():
            continue

        circuit_breaker.reset()

        # Create or continue interaction with ancestor/expiration recovery
        try:
            if interaction is None:
                if resumed_session_id:
                    turn_interaction = client.interactions.create(
                        model=BASIC_MODEL,
                        previous_interaction_id=resumed_session_id,
                        tools=get_tool_schemas(),
                        input=user_prompt
                    )
                    event_name = "RESUMED_SESSION_START"
                else:
                    turn_interaction = client.interactions.create(
                        model=BASIC_MODEL,
                        system_instruction=load_context(active_role),
                        tools=get_tool_schemas(),
                        input=user_prompt
                    )
                    event_name = "NEW_SESSION_START"
            else:
                turn_interaction = client.interactions.create(
                    model=BASIC_MODEL,
                    previous_interaction_id=interaction.id,
                    input=user_prompt
                )
                event_name = "USER_INTERACTION"

            log_interaction(event_name, turn_interaction)

            if getattr(turn_interaction, "status", None) == "failed":
                errs = getattr(turn_interaction, "errors", [])
                print(f"\n[INTERACTION FAILED]: {errs}")
                log_interaction("INTERACTION_FAILED", str(errs))
                continue

            # Inner loop for agent tool execution and self-healing
            turn_failed = False
            while True:
                function_results = []
                for step in (turn_interaction.steps or []):
                    if getattr(step, "type", None) == "function_call":
                        print(f"\n[MODEL REQUESTED TOOL] Name: {step.name}")
                        tool = TOOL_REGISTRY.get(step.name)
                        tool_args = step.arguments or {}
                        intent = tool_args.get("intent")
                        if intent:
                            print(f"[INTENT]: {intent}")

                        if not tool:
                            result = f"Error: Unrecognized tool '{step.name}'."
                        elif (loop_check := circuit_breaker.detect_identical_call_loop(step.name, tool_args))[0]:
                            loop_reason = loop_check[1]
                            print(f"\n[CIRCUIT BREAKER TRIPPED]: {loop_reason}")
                            result = (
                                f"Circuit breaker tripped: {loop_reason}. "
                                "SYSTEM DIRECTIVE: Repetitive tool execution loop detected. "
                                "Do not repeat this identical call. Alter your strategy, verify previous results, or ask the user for clarification."
                            )
                        elif tool.is_approval_required(tool_args) or (escalate_check := circuit_breaker.should_escalate_read(step.name))[0]:
                            if not tool.is_approval_required(tool_args):
                                print(f"\n{'!' * 50}\n[CIRCUIT BREAKER: READ BUDGET EXCEEDED]\n{escalate_check[1]}\n{'!' * 50}")
                            # 1. Format and render visual preview (delegated to cli.py)
                            preview = build_tool_preview(step.name, tool_args)

                            # Early-abort guard: structured preview validation (avoids diff-text false positives)
                            # auto-reject without prompting the user for an action that is guaranteed to fail!

                            if preview.error:
                                print(f"\n{'=' * 50}\n[PREVIEW VALIDATION FAILED]: {step.name}\n{'-' * 50}\n{preview.error}\n{'-' * 50}")
                                result = (
                                    f"Execution rejected automatically: {preview.error}. "
                                    "SYSTEM DIRECTIVE: The proposed action cannot be applied as specified. "
                                    "Verify the target file, exact lines, whitespace, and indentation using read_file, then call the tool again."
                                )
                            else:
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
                                elif user_decision.lower() in ["n", "no", ""]:
                                    print(f"[EXECUTION REJECTED BY USER]: {step.name}")
                                    result = (
                                        f"Execution rejected by user. "
                                        f"SYSTEM DIRECTIVE: The user declined running {step.name}. "
                                        "Acknowledge this, ask how to proceed, or suggest an alternative approach."
                                    )
                                else:
                                    feedback = user_decision
                                    print(f"\n[REJECTED WITH INSTRUCTIONS]: {feedback}")
                                    result = (
                                        f"Execution rejected by user with instructions: '{feedback}'. "
                                        f"SYSTEM DIRECTIVE: Do not run the rejected {step.name}. Revise your approach "
                                        "strictly following the user's instructions above and call the tool again."
                                    )
                        else:
                            # Tier 1: Auto-approved tools (read_file, list_directory)
                            print(f"[AUTO-EXECUTE] Running {step.name}({tool_args})...")
                            result = tool.execute(tool_args)
                            circuit_breaker.record_execution(step.name)

                        # Output tool result and collect for batched response (common to all branches)
                        print(f"[TOOL RESULT]:\n{result}")
                        function_results.append({
                            "type": "function_result",
                            "name": step.name,
                            "call_id": step.id,
                            "result": result
                        })

                if not function_results:
                    break

                next_interaction = client.interactions.create(
                    model=BASIC_MODEL,
                    previous_interaction_id=turn_interaction.id,
                    input=function_results
                )
                log_interaction("TOOL_RESULT_INTERACTION", next_interaction)

                if getattr(next_interaction, "status", None) == "failed":
                    errs = getattr(next_interaction, "errors", [])
                    print(f"\n[INTERACTION FAILED]: {errs}")
                    print("[SYSTEM NOTICE] Turn aborted after tool execution; conversation rolled back to the last completed turn (any approved local changes remain on disk).")
                    log_interaction("INTERACTION_FAILED", str(errs))
                    turn_failed = True
                    break

                turn_interaction = next_interaction

            if turn_failed:
                continue

            # Commit interaction only after the full turn completes without failure
            interaction = turn_interaction
            resumed_session_id = None

            if getattr(interaction, "output_text", None):
                print(f"\n[AGENT]:\n{interaction.output_text}")
            else:
                print("\n[AGENT]: (No text response returned)")

        except Exception as e:
            err_msg = str(e).lower()
            err_code = getattr(e, "code", getattr(e, "status_code", 400))

            # 1. Exact Ancestor Chain Limit: HTTP 400 AND "ancestor" in message
            is_ancestor_limit = (err_code == 400 and "ancestor" in err_msg)

            # 2. Expired, deleted, or invalid session ID: HTTP 404 when attempting to chain
            is_unresolvable_session = (err_code == 404 and (resumed_session_id or interaction is not None))

            if is_ancestor_limit or is_unresolvable_session:
                if is_ancestor_limit:
                    print("\n[SYSTEM NOTICE] Conversation depth limit reached (~25-30 turns). "
                        "Starting fresh interaction with active role context...")
                    event_name = "ANCESTOR_CHAIN_RESET_RECOVERY"
                else:
                    print("\n[SYSTEM NOTICE] Previous session ID was not found or has expired on the server. "
                        "Starting fresh interaction with active role context...")
                    event_name = "SESSION_EXPIRED_RECOVERY"

                # Clear dead chain pointers immediately so a failed recovery won't re-trigger the dead ID
                interaction = None
                resumed_session_id = None

                # Create fresh interaction turn without previous_interaction_id
                # Note: session_record_id is preserved so sessions.json updates correctly on exit
                recovered_interaction = client.interactions.create(
                    model=BASIC_MODEL,
                    system_instruction=load_context(active_role),
                    tools=get_tool_schemas(),
                    input=user_prompt
                )
                log_interaction(event_name, recovered_interaction)

                if getattr(recovered_interaction, "status", None) == "failed":
                    errs = getattr(recovered_interaction, "errors", [])
                    print(f"\n[INTERACTION FAILED]: {errs}")
                    log_interaction("INTERACTION_FAILED", str(errs))
                    continue

                interaction = recovered_interaction

                if getattr(interaction, "output_text", None):
                    print(f"\n[AGENT]:\n{interaction.output_text}")
                else:
                    print("\n[AGENT]: (No text response returned)")
            else:
                # Shields against malformed_tool_call, 429 quota, 500/503 outages, network drops
                print(f"\n[API ERROR {err_code}] {e}")
                print("[SYSTEM NOTICE] Request failed. Session retained; please re-enter prompt or check connection.")
                log_interaction(f"API_ERROR_{err_code}", str(e))
                continue

        except KeyboardInterrupt:
            print("\n\n[Ctrl+C DETECTED DURING EXECUTION] (Use Ctrl+Shift+C to copy)")
            try:
                confirm = input("Interrupt operation and exit? [y/N]: ").strip().lower()
                if confirm in ["y", "yes"]:
                    if interaction is not None:
                        summary = generate_summary(client, interaction.id)
                        save_session(interaction.id, summary, session_record_id, role=active_role)
                        print(f"Session saved: {summary}")
                    print("Terminating agent.")
                    break
                else:
                    print("[OPERATION CANCELLED] Session preserved. Enter your next prompt:")
                    continue
            except (KeyboardInterrupt, EOFError):
                print("\nExiting agent.")
                break
