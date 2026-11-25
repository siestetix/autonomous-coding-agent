"""
config.py - Centralized configuration and path management.
Single source of truth for filesystem locations, environment constants,
and secure credential resolution via Linux secret-tool / OS keyring.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Base directory: The folder containing this repository
BASE_DIR = Path(__file__).resolve().parent

# Workspace directory: Target project workspace (defaults to BASE_DIR, overridable via AGENT_WORKSPACE)
WORKSPACE_DIR = Path(os.getenv("AGENT_WORKSPACE", BASE_DIR)).resolve()

# Persistent file locations
SESSIONS_FILE = BASE_DIR / "sessions.json"
LOG_FILE = BASE_DIR / "agent.log"
CONTEXT_DIR = WORKSPACE_DIR / "context"
JOURNAL_DIR = CONTEXT_DIR / "journal"

# ---------------------------------------------------------------------------
# Model Tiers
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ModelRegistry:
    # Basic / Worker: Fast everyday coding, routine edits, subagent tasks
    BASIC: str = os.getenv("BASIC_MODEL", "gemini-4-hydrogen")
    # Medium / Reasoning: Interactive engineering, multi-file refactoring, debugging
    MEDIUM: str = os.getenv("MEDIUM_MODEL", "gemini-4-neon")
    # Advanced / Escalation: Long-horizon analysis, root cause isolation, verification
    ADVANCED: str = os.getenv("ADVANCED_MODEL", "gemini-4-carbon")
    # Lightweight / Utility: Sub-second extraction, 140-char summaries, metadata
    LIGHTWEIGHT: str = os.getenv("LIGHT_MODEL", "gemini-3.5-flash-lite")

MODELS = ModelRegistry()

BASIC_MODEL = MODELS.BASIC
MEDIUM_MODEL = MODELS.MEDIUM
ADVANCED_MODEL = MODELS.ADVANCED
LIGHTWEIGHT_MODEL = MODELS.LIGHTWEIGHT

def get_workspace_dir() -> Path:
    """Returns the active workspace directory."""
    return WORKSPACE_DIR


def set_workspace_dir(path: Path | str) -> Path:
    """Dynamically updates the workspace and derived context/journal directories."""
    global WORKSPACE_DIR, CONTEXT_DIR, JOURNAL_DIR
    WORKSPACE_DIR = Path(path).resolve()
    CONTEXT_DIR = WORKSPACE_DIR / "context"
    JOURNAL_DIR = CONTEXT_DIR / "journal"
    return WORKSPACE_DIR


def _lookup_keyring() -> str | None:
    """Queries the Linux Secret Service (secret-tool) for gemini_api token."""
    cmd = ["secret-tool", "lookup", "token", "gemini_api"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except FileNotFoundError:
        # Fallback for Flatpak container environments
        try:
            res = subprocess.run(["flatpak-spawn", "--host"] + cmd, capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    except Exception:
        pass
    return None


def _read_env_file() -> str | None:
    """Parses local .env file fallback if present."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return None
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                if k.strip() == "GEMINI_API_KEY" and v.strip():
                    return v.strip().strip("'\"")
    except Exception:
        pass
    return None


def _resolve_gemini_api_key():
    """Resolves GEMINI_API_KEY using short-circuit fallback chain."""
    api_key = os.getenv("GEMINI_API_KEY") or _lookup_keyring() or _read_env_file()
    if api_key:
        os.environ["GEMINI_API_KEY"] = api_key


# Auto-resolve API key when config is imported
_resolve_gemini_api_key()