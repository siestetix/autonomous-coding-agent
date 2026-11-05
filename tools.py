import os
import subprocess
from dataclasses import dataclass
from typing import Callable
from pathlib import Path

# --- Workspace Configuration ---
BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = BASE_DIR

def _resolve_path(path: str) -> Path:
    """Internal helper: Resolves any relative or absolute path against WORKSPACE_DIR.

    Guarantees the target stays strictly inside the workspace boundary.
    Handles symlinks, '..' traversal, and prefix collisions.

    Raises:
        PermissionError: If the path attempts to escape WORKSPACE_DIR.
    """
    # Note: If `path` is absolute (e.g. "/workspace/foo"), Path / path
    # safely evaluates it from root.
    target = (WORKSPACE_DIR / path).resolve()

    # Python 3.9+ built-in boundary check
    if not target.is_relative_to(WORKSPACE_DIR):
        raise PermissionError(f"Access denied: '{path}' is outside the workspace.")

    return target

# --- The Tool Abstraction ---
@dataclass
class Tool:
    """Represents an agent tool with metadata, schema, and security policy."""
    name: str
    schema: dict
    handler: Callable[..., str]
    requires_approval: bool = False  # False = Tier 1 (Auto), True = Tier 2 (HitL)

# --- 1. Tool Implementations ---

def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> str:
    try:
        full_path = _resolve_path(path)
        with open(full_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except PermissionError as e:
        return f"Error: {e}" 
    except FileNotFoundError:
        return f"Error: File '{path}' not found."
    except IsADirectoryError:
        return f"Error: '{path}' is a directory. Use list_directory instead."
    except UnicodeDecodeError:
        return f"Error: Cannot read '{path}' (binary or unsupported encoding)."
    except Exception as e:
        return f"Error reading file '{path}': {e}"

    # Calculate line slice (1-indexed)
    total_lines = len(lines)
    start = max(1, start_line)
    end = total_lines if end_line is None else min(total_lines, end_line)

    if start > total_lines:
        return f"Error: start_line ({start}) exceeds total lines ({total_lines})."

    output_lines = [f"--- File: {path} (Lines {start}-{end} of {total_lines}) ---"]
    for i in range(start, end + 1):
        # Format line with 4-digit line numbers: '   1 | print("hello")'
        output_lines.append(f"{i:4d} | {lines[i - 1].rstrip()}")

    return "\n".join(output_lines)

def list_directory(path: str = ".") -> str:
    """Lists files and folders, filtering out clutter like .git and __pycache__."""
    try:
        full_path = _resolve_path(path)
        entries = os.listdir(full_path)
    except PermissionError as e:
        return f"Error: {e}"
    except FileNotFoundError:
        return f"Error: Directory '{path}' not found."
    except NotADirectoryError:
        return f"Error: '{path}' is a file. Use read_file instead."
    except Exception as e:
        return f"Error listing directory '{path}': {e}"

    dirs = []
    files = []
    # Filter out noisy directories
    ignore_set = {".git", "__pycache__"}

    for name in sorted(entries):
        if name in ignore_set:
            continue
        item_path = os.path.join(full_path, name)
        if os.path.isdir(item_path):
            dirs.append(f"  [DIR]  {name}/")
        else:
            size_kb = os.path.getsize(item_path) / 1024
            files.append(f"  [FILE] {name} ({size_kb:.1f} KB)")

    header = f"--- Directory: {path or '.'} ({len(dirs)} dirs, {len(files)} files) ---"
    return "\n".join([header] + dirs + files)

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
    except KeyboardInterrupt:
        print("\n[SANDBOX EXECUTION ABORTED BY USER]")
        return "Execution interrupted by user (Ctrl+C). The script was killed."
    except Exception as e:
        return f"Error: {str(e)}"


# --- 2. Tool Schemas (Google GenAI Format) ---

read_file_schema = {
    "name": "read_file",
    "description": "Reads contents of a file within the workspace. Returns line-numbered text.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Relative path to the file."},
            "start_line": {"type": "integer", "description": "1-indexed starting line number (default: 1)."},
            "end_line": {"type": "integer", "description": "Ending line number (inclusive). Omit to read to the end."}
        },
        "required": ["path"]
    }
}

list_directory_schema = {
    "name": "list_directory",
    "description": "Lists files and subdirectories at a given relative path (default: current directory).",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Relative directory path to list (default: '.')."}
        }
    }
}

execute_code_schema = {
    "name": "execute_python_code",
    "description": "Executes Python code in an isolated gVisor sandbox. Use this to run scripts, calculate, or test code.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "The raw Python code to execute."}
        },
        "required": ["code"]
    }
}


# --- 3. The Central Tool Registry ---

TOOL_REGISTRY: dict[str, Tool] = {
    "read_file": Tool(
        name="read_file",
        schema=read_file_schema,
        handler=read_file,
        requires_approval=False  # Tier 1: Auto-approved
    ),
    "list_directory": Tool(
        name="list_directory",
        schema=list_directory_schema,
        handler=list_directory,
        requires_approval=False  # Tier 1: Auto-approved
    ),
    "execute_python_code": Tool(
        name="execute_python_code",
        schema=execute_code_schema,
        handler=execute_python_code,
        requires_approval=True   # Tier 2: HitL gate
    )
}

def get_tool_schemas() -> list[dict]:
    """Returns the bundled function schemas for Google Gemini."""
    return [{"type": "function", **tool.schema} for tool in TOOL_REGISTRY.values()]