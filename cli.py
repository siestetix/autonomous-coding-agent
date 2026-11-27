"""
cli.py - Command-line interface input handling, draft protection, and tool preview formatting.
Handles multiline user input (Ctrl+D / END), non-destructive Ctrl+C interrupts, and HitL visual previews.
"""

from dataclasses import dataclass
from diff_utils import colorize_diff, generate_patch_diff, generate_unified_diff, get_file_line_count


@dataclass(frozen=True)
class ToolPreview:
    title: str | None
    body: str | None
    error: str | None = None


def build_tool_preview(tool_name: str, tool_args: dict) -> ToolPreview:
    """Generates a structured ToolPreview with an optional validation error."""
    match tool_name:
        case "execute_python_code":
            title = "[PROPOSED CODE FOR SANDBOX EXECUTION]"
            lines = tool_args.get("code", "").splitlines()
            body = "\n".join(f"{i:3d} | {line}" for i, line in enumerate(lines, 1))
            return ToolPreview(title, body)

        case "write_file":
            target_path = tool_args.get("path", "")
            title = f"[PROPOSED FILE MODIFICATION]: {target_path}"
            raw_diff = generate_unified_diff(target_path, tool_args.get("content", ""))
            body = colorize_diff(raw_diff)
            return ToolPreview(title, body)

        case "patch_file":
            target_path = tool_args.get("path", "")
            title = f"[PROPOSED PATCH MODIFICATION]: {target_path}"
            raw_diff, error = generate_patch_diff(
                target_path,
                tool_args.get("search_block", ""),
                tool_args.get("replace_block", "")
            )
            if error or raw_diff is None:
                return ToolPreview(title, None, error)
            body = colorize_diff(raw_diff)
            return ToolPreview(title, body)

        case "read_file":
            target_path = tool_args.get("path", "")
            title = f"[APPROVAL REQUIRED TO READ FILE]: {target_path}"
            total_lines = get_file_line_count(target_path)
            if total_lines is None:
                return ToolPreview(title, None, f"File '{target_path}' not found")

            start = max(1, tool_args.get("start_line") or 1)
            end = tool_args.get("end_line") or total_lines
            body = (
                f"Target: {target_path} (total lines: {total_lines})\n"
                f"Requested Slice: lines {start} to {end}\n"
                "Note: Confirmation required to verify target and prevent context sprawl."
            )
            return ToolPreview(title, body)

        case _:
            return ToolPreview(None, None)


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