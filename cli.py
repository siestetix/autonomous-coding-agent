"""
cli.py - Command-line interface input handling, draft protection, and tool preview formatting.
Handles multiline user input (Ctrl+D / END), non-destructive Ctrl+C interrupts, and HitL visual previews.
"""

from diff_utils import colorize_diff, generate_patch_diff, generate_unified_diff, get_file_line_count


def format_tool_preview(tool_name: str, tool_args: dict) -> tuple[str | None, str | None]:
    """Generates a formatted (title, body) preview for approval-gated tools."""
    match tool_name:
        case "execute_python_code":
            title = "[PROPOSED CODE FOR SANDBOX EXECUTION]"
            lines = tool_args.get("code", "").splitlines()
            body = "\n".join(f"{i:3d} | {line}" for i, line in enumerate(lines, 1))
            return title, body

        case "write_file":
            target_path = tool_args.get("path", "")
            title = f"[PROPOSED FILE MODIFICATION]: {target_path}"
            raw_diff = generate_unified_diff(target_path, tool_args.get("content", ""))
            body = colorize_diff(raw_diff)
            return title, body

        case "patch_file":
            target_path = tool_args.get("path", "")
            title = f"[PROPOSED PATCH MODIFICATION]: {target_path}"
            raw_diff = generate_patch_diff(
                target_path,
                tool_args.get("search_block", ""),
                tool_args.get("replace_block", "")
            )
            body = colorize_diff(raw_diff)
            return title, body

        case "read_file":
            target_path = tool_args.get("path", "")
            title = f"[APPROVAL REQUIRED TO READ SENSITIVE/LARGE FILE]: {target_path}"
            total_lines = get_file_line_count(target_path)
            if total_lines is None:
                return title, f"--- Error: File '{target_path}' not found ---"

            start = max(1, tool_args.get("start_line") or 1)
            end = tool_args.get("end_line") or total_lines
            body = (
                f"Target: {target_path} (total lines: {total_lines})\n"
                f"Requested Slice: lines {start} to {end}\n"
                "Note: Reading logs, historical journals, or git internals requires confirmation to prevent context bloat."
            )
            return title, body

        case _:
            return None, None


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