"""
context.py - Context loader for role-specific and shared system instructions.
Loads markdown files from CONTEXT_DIR with UTF-8 encoding.
"""

from pathlib import Path
from config import CONTEXT_DIR


def get_blocked_context_files() -> set[str]:
    """Returns the names and relative paths of all system instruction, memory,
    scratchpad, and role persona files that must never be read by tools.
    """
    blocked = set()
    if CONTEXT_DIR.exists():
        for p in CONTEXT_DIR.glob("*.md"):
            blocked.add(p.name)
            blocked.add(f"context/{p.name}")
    return blocked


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