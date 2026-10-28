import os
import subprocess
import shutil
import json
from datetime import datetime
from google import genai

# --- Configuration & Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_DIR = BASE_DIR
SESSIONS_FILE = os.path.join(BASE_DIR, "sessions.json")
LOG_FILE = os.path.join(BASE_DIR, "agent.log")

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
        data = json.dumps(interaction.model_dump(), indent=2) if interaction else "{}"
        entry = (
            f"\n{'='*80}\n"
            f"[{timestamp}] EVENT: {event_name} | ID: {interaction_id}\n"
            f"{data}\n"
            f"{'='*80}\n"
        )
        with open(LOG_FILE, "a") as f:
            f.write(entry)
    except Exception as e:
        print(f"[LOGGING ERROR]: {e}")

def load_sessions() -> list[dict]:
    """Loads saved sessions from disk."""
    try:
        with open(SESSIONS_FILE, "r") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_session(latest_session_id: str, summary: str, original_session_id: str | None = None):
    """Saves or updates a session entry in sessions.json while preserving creation timestamp."""
    sessions = load_sessions()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    if original_session_id:
        for item in sessions:
            if item.get("id") == original_session_id:
                item["id"] = latest_session_id
                item["summary"] = summary
                break
        else:
            sessions.insert(0, {"id": latest_session_id, "timestamp": timestamp, "summary": summary})
    else:
        sessions.insert(0, {"id": latest_session_id, "timestamp": timestamp, "summary": summary})

    try:
        with open(SESSIONS_FILE, "w") as f:
            json.dump(sessions, f, indent=2)
    except Exception as e:
        print(f"\n[WARNING] Could not save session to {SESSIONS_FILE}: {e}")

def select_session() -> str | None:
    """Presents a menu of previous sessions or starts a fresh one."""
    sessions = load_sessions()
    if not sessions:
        return None

    print("\n--- Previous Sessions ---")
    for idx, s in enumerate(sessions, 1):
        print(f"  [{idx}] {s.get('timestamp')} - {s.get('summary')}")
    print("  [N] Start fresh session")
    choice = input("\nSelect session to resume (number or 'N'): ").strip().lower()
    if choice.isdigit() and 1 <= int(choice) <= len(sessions):
        chosen_id = sessions[int(choice) - 1]["id"]
        print(f"Resuming session: {chosen_id}")
        return chosen_id
    return None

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
    """Collects multiline user input until EOF (Ctrl+D) or 'END' on a new line."""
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
    return "\n".join(lines).strip()

client = genai.Client()
print("Initiating local execution agent... (Type 'exit' or 'quit' to close)")

resumed_session_id = select_session()
interaction = None 

# Outer loop for continous user input
while True:
    user_prompt = get_user_input()

    if user_prompt.strip().lower() in ['exit', 'quit']:
        if interaction is not None:
            print("\nGenerating session summary...")
            summary = generate_summary(client, interaction.id)
            save_session(interaction.id, summary, resumed_session_id)
            print(f"Session saved: {summary}")
        print("Terminating agent.")
        break

    if not user_prompt.strip():
        continue

    # 1. If this is the FIRST prompt, create the interaction session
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
                generation_config={"temperature": 0.0},
                tools=[{"type": "function", **execute_code_schema}],
                input=user_prompt
            )
            event_name = "NEW_SESSION_START"

    # 2. For all subsequent prompts, pass the previous_interaction_id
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
