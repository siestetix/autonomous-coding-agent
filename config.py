"""
config.py - Centralized configuration and path management.
Single source of truth for filesystem locations and environment constants.
"""

from pathlib import Path

# Base directory: The folder containing this repository
BASE_DIR = Path(__file__).resolve().parent

# Workspace directory: Where the agent reads, writes, and executes code
WORKSPACE_DIR = BASE_DIR

# Persistent file locations
SESSIONS_FILE = BASE_DIR / "sessions.json"
LOG_FILE = BASE_DIR / "agent.log"
CONTEXT_DIR = BASE_DIR / "context"