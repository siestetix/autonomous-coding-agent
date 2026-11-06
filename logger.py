"""
logger.py - Audit logging for all agent interactions and tool executions.
Appends formatted JSON/string payloads to agent.log without crashing on failures.
"""

import json
from datetime import datetime
from config import LOG_FILE


def log_interaction(event_name: str, interaction):
    """Appends full interaction payload to agent.log."""
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        interaction_id = getattr(interaction, "id", "N/A")

        if hasattr(interaction, "model_dump"):
            data = json.dumps(interaction.model_dump(), indent=2, default=str)
        elif interaction:
            data = str(interaction)
        else:
            data = "{}"

        entry = (
            f"\n{'='*80}\n"
            f"[{timestamp}] EVENT: {event_name} | ID: {interaction_id}\n"
            f"{data}\n"
            f"{'='*80}\n"
        )
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception as e:
        print(f"[LOGGING ERROR]: {e}")