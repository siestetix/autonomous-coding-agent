"""
context.py - Context loader for role-specific and shared system instructions.
Loads markdown files from CONTEXT_DIR with UTF-8 encoding.
"""

from config import CONTEXT_DIR


def load_context(role: str = "engineer") -> str:
    """Loads shared guidelines, role context, project memory, and scratchpad into system instructions."""
    parts = []
    for filename in ["shared.md", f"{role}.md", "project_memory.md", "scratchpad.md"]:
        path = CONTEXT_DIR / filename
        try:
            content = path.read_text(encoding="utf-8").strip()
            if content:
                parts.append(content)
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"[WARNING] Could not read {path}: {e}")

    return "\n\n".join(parts)