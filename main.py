import os
import subprocess
import shutil
import json
from datetime import datetime
from google import genai
from google.genai import errors

# --- Configuration & Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = BASE_DIR
SESSIONS_FILE = os.path.join(BASE_DIR, "sessions.json")
LOG_FILE = os.path.join(BASE_DIR, "agent.log")
CONTEXT_DIR = os.path.join(BASE_DIR, "context")

def execute_python_code(code: str) -> str:
    """Executes Python code inside an ephemeral gVisor container."""
    docker_command = [
        "flatpak-spawn", "--host", "podman", "run", "--rm", "-i",
        "--runtime-flag=ignore-cgroups",
        "--runtime", "/usr/local/bin/runsc",
        "--network", "none",
        "--userns=keep-id",
        "--read-only",
        "--tmpfs", "/tmp:rw,size=64m",
        "-v", f"{WORKSPACE_DIR}:/workspace:rw",
        "--workdir", "/workspace",
        "python:3.11-slim",
        "python3", "-c", code
    ]

    print("\n[LOCAL EXECUTION] Running generated code in gVisor sandbox...")
    try:
        result = subprocess.run(
            docker_command,
            capture_output=True,
            text=True,
            timeout=10
        )

        if result.returncode == 0:
            return result.stdout or "Execution successful (no output)."
        return f"Execution failed:\n{result.stderr}\n\nSYSTEM DIRECTIVE: Analyze the traceback above, correct the code, and call the tool again."
    except subprocess.TimeoutExpired:
        return "Error: Execution timed out."
    except Exception as e:
        return f"Error: {str(e)}"

execute_code_schema = {
    "name": "execute_python_code",
    "description": "Executes Python code locally. Use this to run scripts, perform mathematical calculations, or interact with the fylesystem.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "The raw Python code to execute."
            }
        },
        "required": ["code"]
    }
}

def log_interaction(event_name: str, interaction):
    """Appends full interaction payload to agent.log."""
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        interaction_id = getattr(interaction, "id", "N/A")
        
        if hasattr(interaction, "model_dump"):
            data = json.dumps(interaction.model_dump(), indent=2, default=str)
        elif interaction:
            data = str(interaction)
        else:
            data = "{}"
        
        entry = (
            f"\n{'='*80}\n"
            f"[{timestamp}] EVENT: {event_name} | ID: {interaction_id}\n"
            f"{data}\n"
            f"{'='*80}\n"
        )
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception as e:
        print(f"[LOGGING ERROR]: {e}")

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

def load_sessions() -> list[dict]:
    """Loads saved sessions from disk."""
    try:
        with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        print(f"\n[WARNING] '{SESSIONS_FILE}' is corrupted or invalid JSON ({e}). Starting with an empty session list.")
        return []

def save_session(latest_session_id: str, summary: str, original_session_id: str | None = None, role: str = "engineer"):
    """Saves or updates a session entry in sessions.json while preserving creation timestamp."""
    sessions = load_sessions()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    if original_session_id:
        for item in sessions:
            if item.get("id") == original_session_id:
                item["id"] = latest_session_id
                item["summary"] = summary
                item["role"] = role
                break
        else:
            sessions.insert(0, {"id": latest_session_id, "timestamp": timestamp, "summary": summary, "role": role})
    else:
        sessions.insert(0, {"id": latest_session_id, "timestamp": timestamp, "summary": summary, "role": role})

    try:
        with open(SESSIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(sessions, f, indent=2)
    except Exception as e:
        print(f"\n[WARNING] Could not save session to {SESSIONS_FILE}: {e}")

def select_session() -> tuple[str | None, str]:
    """Presents a menu of previous sessions or starts a fresh one with a chosen role."""
    sessions = load_sessions()
    if sessions:
        print("\n--- Previous Sessions ---")
        for idx, s in enumerate(sessions, 1):
            role_tag = f" [{s.get('role', 'engineer')}]"
            print(f"  [{idx}]{role_tag} {s.get('timestamp')} - {s.get('summary')}")
        print("  [N] Start fresh session")
        choice = input("\nSelect session to resume (number or 'N'): ").strip().lower()
        if choice.isdigit() and 1 <= int(choice) <= len(sessions):
            chosen = sessions[int(choice) - 1]
            print(f"Resuming session: {chosen['id']}")
            return chosen["id"], chosen.get("role", "engineer")

    # Fresh session role selection
    print("\n--- Available Roles ---")
    print("  [1] Software Engineer (Default)")
    print("  [2] Python Tutor")
    role_choice = input("Select role (1 or 2, default 1): ").strip()
    role = "python_tutor" if role_choice == "2" else "engineer"
    return None, role

def generate_summary(client: genai.Client, interaction_id: str) -> str:
    """Generates an automatic summary (under 140 chars) on exit."""
    try:
        summary_interaction = client.interactions.create(
            model="gemini-3.8-flash",
            previous_interaction_id=interaction_id,
            input="Provide a brief summary of our conversation in under 140 characters. Output only the summary, nothing else."
        )
        log_interaction("EXIT_SUMMARY_INTERACTION", summary_interaction)
        return summary_interaction.output_text.strip()
    except Exception as e:
        log_interaction(f"EXIT_SUMMARY_ERROR: {e}", None)
        return "Session ended without summary."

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
                        input=user_prompt
                    )
                    event_name = "RESUMED_SESSION_START"
                else:
                    interaction = client.interactions.create(
                        model="gemini-3.8-flash",
                        system_instruction=load_context(active_role),
                        generation_config={"temperature": 0.0},
                        tools=[{"type": "function", **execute_code_schema}],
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

                        if step.name == "execute_python_code":
                            generated_code = step.arguments.get("code", "")

                            print("\n" + "=" * 50)
                            print("[PROPOSED CODE FOR SANDBOX EXECUTION]:")
                            print("-" * 50)
                            for i, line in enumerate(generated_code.splitlines(), 1):
                                print(f"{i:3d} | {line}")
                            print("=" * 50)

                            approval = input("Approve execution in sandbox? [y/N]: ").strip().lower()

                            if approval in ["y", "yes"]:
                                result = execute_python_code(generated_code)
                            else:
                                print("[EXECUTION REJECTED BY USER]")
                                result = "Execution rejected by user. SYSTEM DIRECTIVE: The user declined running this code. Acknowledge this, ask the user how they would like to proceed, or suggest an alternative approach."

                            print(f"[LOCAL EXECUTION RESULT]:\n{result}")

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
                    tools=[{"type": "function", **execute_code_schema}],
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