import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Callable
from pathlib import Path
from config import WORKSPACE_DIR
from context import get_blocked_context_files

MAX_READ_LINES: int = 100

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

def _is_system_instruction_file(full_path: Path) -> bool:
    """Checks whether the file is in the list of files loaded into system instructions or role contexts."""
    try:
        blocked_files = get_blocked_context_files()
        context_dir = (WORKSPACE_DIR / "context").resolve()
        if full_path.parent.resolve() == context_dir and full_path.suffix.lower() == ".md":
            return True
        if full_path.name in blocked_files:
            return True
    except Exception:
        pass
    return False

def _read_file_requires_approval(args: dict) -> bool:
    """Evaluates whether reading a specific file requires Tier 2 human approval.

    Auto-approved (Tier 1): Regular source code, configs, markdown docs.
    Approval-gated (Tier 2): System context files, raw logs, historical journals, and git internals.
    """
    path = args.get("path", "")
    if not path:
        return False

    try:
        full_path = _resolve_path(path)
    except Exception:
        return False

    if full_path.suffix.lower() == ".log":
        return True

    if _is_system_instruction_file(full_path):
        return True

    journal_dir = (WORKSPACE_DIR / "context" / "journal").resolve()
    if full_path.is_relative_to(journal_dir):
        return True

    if ".git" in full_path.parts:
        return True

    return False

# --- The Tool Abstraction ---
@dataclass
class Tool:
    """Represents an agent tool with metadata, schema, and security policy."""
    name: str
    schema: dict
    handler: Callable[..., str]
    requires_approval: bool | Callable[[dict], bool] = False

    def is_approval_required(self, args: dict) -> bool:
        if callable(self.requires_approval):
            return self.requires_approval(args)
        return bool(self.requires_approval)

    def execute(self, args: dict | None) -> str:
        """Executes the tool handler with validated keyword arguments."""
        if args is None:
            args = {}
        elif not isinstance(args, dict):
            return (
                f"Error executing tool '{self.name}': invalid arguments "
                f"(expected dict, got {type(args).__name__})."
            )

        try:
            return self.handler(**args)
        except TypeError as e:
            return (
                f"Error executing tool '{self.name}': invalid arguments ({e}). "
                "Verify required and supported parameters against the tool schema and retry."
            )

class CircuitBreaker:
    """Turn-scoped circuit breaker enforcing read budgets and sprawl prevention."""

    def __init__(self, max_free_reads: int = 2, max_identical_repeats: int = 2):
        self.max_free_reads = max_free_reads
        self.max_identical_repeats = max_identical_repeats
        self.reads_this_turn: int = 0
        self.call_history: list[tuple[str, str]] = []

    def reset(self) -> None:
        """Resets turn-scoped counters when a new user prompt begins."""
        self.reads_this_turn = 0
        self.call_history.clear()

    def should_escalate_read(self, tool_name: str) -> tuple[bool, str | None]:
        """Determines if a read_file call should be dynamically escalated to Tier 2."""
        if tool_name == "read_file" and self.reads_this_turn >= self.max_free_reads:
            return (
                True,
                f"Read budget threshold exceeded ({self.reads_this_turn} reads already performed this turn)."
            )
        return False, None

    def detect_identical_call_loop(self, tool_name: str, tool_args: dict) -> tuple[bool, str | None]:
        """Detects if the exact same tool and arguments are being called repeatedly."""
        arg_signature = str(tuple(sorted((k, str(v)) for k, v in tool_args.items() if k != "intent")))
        entry = (tool_name, arg_signature)
        self.call_history.append(entry)

        if len(self.call_history) >= self.max_identical_repeats:
            recent = self.call_history[-self.max_identical_repeats:]
            if all(e == entry for e in recent):
                return (
                    True,
                    f"Identical call to '{tool_name}' repeated {self.max_identical_repeats} consecutive times."
                )
        return False, None

    def record_execution(self, tool_name: str) -> None:
        """Records a completed execution to update turn metrics."""
        if tool_name == "read_file":
            self.reads_this_turn += 1

# --- 1. Tool Implementations ---

def read_file(path: str, start_line: int = 1, end_line: int | None = None, intent: str = "") -> str:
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

    if start > total_lines:
        return f"Error: start_line ({start}) exceeds total lines ({total_lines})."

    requested_end = total_lines if end_line is None else min(total_lines, end_line)

    is_truncated = False
    if requested_end - start + 1 > MAX_READ_LINES:
        end = start + MAX_READ_LINES - 1
        is_truncated = True
    else:
        end = requested_end

    header = f"--- File: {path} (Lines {start}-{end} of {total_lines})"
    if is_truncated:
        header += f" [Truncated: {MAX_READ_LINES} line limit]"
    header += " ---"

    output_lines = [header]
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

def write_file(path: str, content: str, intent: str = "") -> str:
    """Writes content to a file in the workspace using atomic replacement.
    Automatically creates any missing parent directories.
    """
    if path.endswith(("/", "\\")):
        return f"Error: '{path}' indicates a directory (trailing slash). write_file can only write files."
    try:
        target = _resolve_path(path)
    except PermissionError as e:
        return f"Error: {e}"

    if target.exists() and target.is_dir():
        return f"Error: '{path}' is a directory. Cannot overwrite a directory with a file."

    temp_path = None
    try:
        # 1. Ensure parent directories exist
        target.parent.mkdir(parents=True, exist_ok=True)

        # 2. Write to a temporary file in the same directory (required for atomic rename)
        with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as f:
            f.write(content)
            temp_path = Path(f.name)

        # 3. Instant atomic pointer swap
        os.replace(temp_path, target)

        line_count = len(content.splitlines())
        return f"Successfully wrote {len(content.encode('utf-8'))} bytes ({line_count} lines) to '{path}'."
    except Exception as e:
        # Clean up temporary file if write failed midway
        if temp_path and temp_path.exists():
            temp_path.unlink()
        return f"Error writing to '{path}': {e}"

def patch_file(path: str, search_block: str, replace_block: str, intent: str = "") -> str:
    """Performs a surgical search-and-replace on a unique block of text in an existing file.
    Uses atomic replacement and enforces exact, non-ambiguous matches.
    """
    if not search_block:
        return "Error: search_block cannot be empty."

    try:
        target = _resolve_path(path)
    except PermissionError as e:
        return f"Error: {e}"

    if not target.exists():
        return f"Error: File '{path}' does not exist. Use write_file to create new files."
    if not target.is_file():
        return f"Error: '{path}' is a directory, not a regular file."

    try:
        raw_content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"Error: Cannot patch '{path}' (binary or unsupported encoding)."
    except Exception as e:
        return f"Error reading '{path}': {e}"

    # Normalize line endings to avoid CRLF / LF mismatches
    content = raw_content.replace("\r\n", "\n")
    search = search_block.replace("\r\n", "\n")
    replace = replace_block.replace("\r\n", "\n")

    # Strict uniqueness check
    match_count = content.count(search)
    if match_count == 0:
        return (
            f"Error: search_block not found in '{path}'. "
            "Ensure exact whitespace and indentation matching. Use read_file to inspect lines."
        )
    if match_count > 1:
        return (
            f"Error: search_block is ambiguous (matches {match_count} times in '{path}'). "
            "Include more surrounding context lines to make the match unique."
        )

    # 1 = replace at most 1 occurrence (defense-in-depth)
    new_content = content.replace(search, replace, 1)

    # Atomic write to disk
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8") as f:
            f.write(new_content)
            temp_path = Path(f.name)

        os.replace(temp_path, target)
        return f"Successfully patched '{path}' (1 occurrence replaced)."
    except Exception as e:
        if temp_path and temp_path.exists():
            temp_path.unlink()
        return f"Error writing patch to '{path}': {e}"

def execute_python_code(code: str, intent: str = "") -> str:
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
    "description": "Reads contents of a file within the workspace. Returns line-numbered text (max 100 lines per call, auto-truncated if exceeded).",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Relative path to the file."},
            "start_line": {"type": "integer", "description": "1-indexed starting line number (default: 1)."},
            "end_line": {"type": "integer", "description": "Ending line number (inclusive). Capped at 100 lines from start_line."},
            "intent": {"type": "string", "description": "The specific reason or objective for reading this file."}
        },
        "required": ["path", "intent"]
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

write_file_schema = {
    "name": "write_file",
    "description": "Writes full content to a file within the workspace. Creates parent directories automatically. Overwrites existing files atomically.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Relative path to the file to create or overwrite."},
            "content": {"type": "string", "description": "The full text content to write."},
            "intent": {"type": "string", "description": "The specific reason or objective for creating or writing this file."}
        },
        "required": ["path", "content", "intent"]
    }
}

patch_file_schema = {
    "name": "patch_file",
    "description": "Performs a surgical search-and-replace on a unique block of text in an existing file. The search_block must match uniquely.",
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Relative path to the existing file to patch."},
            "search_block": {"type": "string", "description": "The exact existing lines to find. Must match uniquely."},
            "replace_block": {"type": "string", "description": "The new replacement lines."},
            "intent": {"type": "string", "description": "The specific reason or objective for applying this patch."}
        },
        "required": ["path", "search_block", "replace_block", "intent"]
    }
}

execute_code_schema = {
    "name": "execute_python_code",
    "description": "Executes Python code in an isolated gVisor sandbox. Use this to run scripts, calculate, or test code.",
    "parameters": {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "The raw Python code to execute."},
            "intent": {"type": "string", "description": "The specific reason or objective for running this code."}
        },
        "required": ["code", "intent"]
    }
}


# --- 3. The Central Tool Registry ---

TOOL_REGISTRY: dict[str, Tool] = {
    "read_file": Tool(
        name="read_file",
        schema=read_file_schema,
        handler=read_file,
        requires_approval=_read_file_requires_approval  # Tier 1 for regular files; Tier 2 for logs, journals, .git
    ),
    "list_directory": Tool(
        name="list_directory",
        schema=list_directory_schema,
        handler=list_directory,
        requires_approval=False  # Tier 1: Auto-approved
    ),
    "write_file": Tool(
        name="write_file",
        schema=write_file_schema,
        handler=write_file,
        requires_approval=True   # Tier 2: HitL gate
    ),
    "patch_file": Tool(
        name="patch_file",
        schema=patch_file_schema,
        handler=patch_file,
        requires_approval=True   # Tier 2: HitL gate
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
