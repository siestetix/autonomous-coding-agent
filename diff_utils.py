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
            # Uniformly ensure every line ends with \n to avoid smashed diff lines
            old_lines = [line + "\n" for line in target.read_text(encoding="utf-8").splitlines()]
            old_file_header = f"a/{path}"
    except Exception:
        pass

    new_lines = [line + "\n" for line in new_content.splitlines()]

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


def generate_patch_diff(path: str, search_block: str, replace_block: str) -> tuple[str | None, str | None]:
    """Generates a unified diff for a surgical patch and returning (diff_text, error)."""
    if not search_block or not str(search_block).strip():
        return None, "search_block cannot be empty in patch_file"

    try:
        target = _resolve_path(path)
        if not target.exists() or not target.is_file():
            return None, f"File '{path}' not found"

        content = target.read_text(encoding="utf-8").replace("\r\n", "\n")
        search = search_block.replace("\r\n", "\n")
        replace = replace_block.replace("\r\n", "\n")

        count = content.count(search)
        if count == 0:
            return None, f"search_block not found in '{path}'"
        if count > 1:
            return None, f"search_block is ambiguous (matches {count} times)"

        # 1 = replace at most 1 occurrence (defense-in-depth)
        patched_content = content.replace(search, replace, 1)
        return generate_unified_diff(path, patched_content), None
    except Exception as e:
        return None, f"Error generating diff: {e}"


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


def get_file_line_count(path: str) -> int | None:
    """Returns the total line count of a workspace file, or None if the file does not exist."""
    try:
        target = _resolve_path(path)
        if target.exists() and target.is_file():
            return len(target.read_text(encoding="utf-8", errors="replace").splitlines())
    except Exception:
        pass
    return None
