"""
diff_utils.py - Unified diff generation and ANSI colorization for file modifications.
Enables visual, Git-style diff previews in the Human-in-the-Loop approval gate.
"""

import difflib
from pathlib import Path
from tools import _resolve_path


def generate_unified_diff(path: str, new_content: str) -> str:
    """
    Generates a Git-style unified diff between the current file and proposed content.
    If the file does not exist yet, diffs against an empty file.
    """
    old_lines = []
    old_file_header = "/dev/null"

    try:
        target = _resolve_path(path)
        if target.exists() and target.is_file():
            old_lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
            old_file_header = f"a/{path}"
    except Exception:
        pass

    new_lines = [line + ("\n" if not line.endswith("\n") else "") for line in new_content.splitlines()]

    diff = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=old_file_header,
            tofile=f"b/{path}",
            n=3,
        )
    )

    return "".join(diff) if diff else "(no changes)"


def colorize_diff(diff_text: str) -> str:
    """Applies ANSI terminal color codes to a unified diff for readable CLI review."""
    GREEN = "\033[32m"
    RED = "\033[31m"
    CYAN = "\033[36m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

    colored_lines = []
    for line in diff_text.splitlines():
        if line.startswith("---") or line.startswith("+++"):
            colored_lines.append(f"{BOLD}{line}{RESET}")
        elif line.startswith("-"):
            colored_lines.append(f"{RED}{line}{RESET}")
        elif line.startswith("+"):
            colored_lines.append(f"{GREEN}{line}{RESET}")
        elif line.startswith("@@"):
            colored_lines.append(f"{CYAN}{line}{RESET}")
        else:
            colored_lines.append(line)

    return "\n".join(colored_lines)
