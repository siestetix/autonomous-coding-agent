import os
import json
from datetime import datetime
from google import genai
from google.genai import errors
from config import BASE_DIR, SESSIONS_FILE, LOG_FILE, CONTEXT_DIR
from tools import TOOL_REGISTRY, get_tool_schemas
from logger import log_interaction
from session import generate_summary, load_sessions, save_session, select_session

def load_context(role: str = "engineer") -> str:
    """Loads shared guidelines and role-specific context into system instructions."""
    parts = []
    for filename in ["shared.md", f"{role}.md"]:
        path = os.path.join(CONTEXT_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    parts.append(content)
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"[WARNING] Could not read {path}: {e}")

    return "\n\n".join(parts)

def get_user_input() -> str:
    """Collects multiline user input until EOF (Ctrl+D) or 'END' on a new line.
    Protects drafts from accidental Ctrl+C copy shortcuts."""
    print("\n[USER] (Paste/type freely; press Ctrl+D or type 'END' on a new line to submit):")
    lines = []
    while True:
        try:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        except EOFError:
            break
        except KeyboardInterrupt:
            print("\n[Ctrl+C DETECTED] (Note: Use Ctrl+Shift+C to copy in terminal)")
            try:
                action = "Discard draft and exit?" if lines else "Terminate agent and save session?"
                confirm = input(f"{action} [y/N]: ").strip().lower()
                if confirm in ["y", "yes"]:
                    return "exit"
                # Accidental press: preserve everything
                print("Draft preserved. Continue typing (Ctrl+D or 'END' to submit):")
                continue
            except (KeyboardInterrupt, EOFError):
                # A second immediate Ctrl+C signals intent to force exit
                return "exit"
    return "\n".join(lines).strip()

if __name__ == "__main__":
    client = genai.Client()
    print("Initiating local execution agent... (Type 'exit' or 'quit' to close)")

    resumed_session_id, active_role = select_session()
    session_record_id = resumed_session_id  # Tracks the persistent row in sessions.json
    interaction = None 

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

        # Create or continue interaction with ancestor/expiration recovery
        try:
            if interaction is None:
                if resumed_session_id:
                    interaction = client.interactions.create(
                        model="gemini-3.8-flash",
                        previous_interaction_id=resumed_session_id,
                        tools=get_tool_schemas(),
                        input=user_prompt
                    )
                    event_name = "RESUMED_SESSION_START"
                else:
                    interaction = client.interactions.create(
                        model="gemini-3.8-flash",
                        system_instruction=load_context(active_role),
                        generation_config={"temperature": 0.0},
                        tools=get_tool_schemas(),
                        input=user_prompt
                    )
                    event_name = "NEW_SESSION_START"
            else:
                interaction = client.interactions.create(
                    model="gemini-3.8-flash",
                    previous_interaction_id=interaction.id,
                    input=user_prompt
                )
                event_name = "USER_INTERACTION"

            log_interaction(event_name, interaction)

            # Inner loop for agent tool execution and self-healing
            while True:
                tool_called = False
                for step in interaction.steps:
                    if step.type == "function_call":
                        tool_called = True
                        print(f"\n[MODEL REQUESTED TOOL] Name: {step.name}")
                        tool=TOOL_REGISTRY.get(step.name)
                        tool_args = step.arguments or {}

                        if not tool:
                            result = f"Error: Unrecognized tool '{step.name}'."
                        elif tool.requires_approval:
                            # 1. Custom preview depending on the tool
                            if step.name == "execute_python_code":
                                generated_code = tool_args.get("code", "")
                                print("\n" + "=" * 50)
                                print("[PROPOSED CODE FOR SANDBOX EXECUTION]:")
                                print("-" * 50)
                                for i, line in enumerate(generated_code.splitlines(), 1):
                                    print(f"{i:3d} | {line}")
                                print("-" * 50)
                            else:
                                print(f"\n[APPROVAL REQUIRED] Tool: {step.name}")
                                print(f"Arguments: {tool_args}")

                            # 2. Universal approval & feedback prompt
                            prompt_msg = f"Approve execution of {step.name}? [y = approve, n = reject, or type instructions]: "
                            user_decision = input(prompt_msg).strip()

                            # 3. Decision handling
                            if user_decision.lower() in ["y", "yes"]:
                                result = tool.handler(**tool_args)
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
                            result = tool.handler(**tool_args)

                        # Output tool result and report back to Gemini (common to all branches)
                        print(f"[TOOL RESULT]:\n{result}")

                        interaction = client.interactions.create(
                            model="gemini-3.8-flash",
                            previous_interaction_id=interaction.id,
                            input=[{
                                "type": "function_result",
                                "name": step.name,
                                "call_id": step.id,
                                "result": result
                            }]
                        )
                        log_interaction("TOOL_RESULT_INTERACTION", interaction)
                        break
                
                if not tool_called:
                    break

            print(f"\n[AGENT]:\n{interaction.output_text}")
            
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

                # Create fresh interaction turn without previous_interaction_id
                # Note: session_record_id is preserved so sessions.json updates correctly on exit
                interaction = client.interactions.create(
                    model="gemini-3.8-flash",
                    system_instruction=load_context(active_role),
                    generation_config={"temperature": 0.0},
                    tools=get_tool_schemas(),
                    input=user_prompt
                )
                # Remove any stale resumed_session_id pointer for subsequent turns
                resumed_session_id = None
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