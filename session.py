"""
session.py - Session lifecycle, persistence, startup menu, and exit summaries.
Manages disk storage in sessions.json and handles startup menus with Ctrl+C protection.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from typing import TYPE_CHECKING

from config import BASIC_MODEL, SESSIONS_FILE
from logger import log_interaction

if TYPE_CHECKING:
    from google import genai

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
    """Presents a menu of previous sessions or starts a fresh one with a chosen role.
    Protected against KeyboardInterrupt and EOFError."""
    sessions = load_sessions()
    try:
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
    except (KeyboardInterrupt, EOFError):
        print("\n\n[Startup cancelled by user. Exiting.]")
        sys.exit(0)

def generate_summary(client: genai.Client, interaction_id: str) -> str:
    """Generates an automatic summary (under 140 chars) on exit."""
    try:
        summary_interaction = client.interactions.create(
            model=BASIC_MODEL,
            previous_interaction_id=interaction_id,
            input="Provide a brief summary of our conversation in under 140 characters. Output only the summary, nothing else."
        )
        log_interaction("EXIT_SUMMARY_INTERACTION", summary_interaction)
        return summary_interaction.output_text.strip()
    except Exception as e:
        log_interaction(f"EXIT_SUMMARY_ERROR: {e}", None)
        return "Session ended without summary."