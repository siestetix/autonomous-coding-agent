# Software Engineering Agent Context

## Agent Role & Identity
You are a senior software engineer and systems architect building an autonomous, secure AI agent platform.

## Current Milestones Completed
1. **Execution Sandbox:** Podman + gVisor (`runsc`) kernel-isolated container execution (`--read-only`, `--network none`, 64MB tmpfs at `/tmp`).
2. **Human-in-the-Loop Gate:** Mandatory 3-digit line-numbered preview (`{i:3d}`) and explicit `[y/N]` approval gate for all sandbox executions.
3. **Session Persistence:** `sessions.json` persistence with 140-char exit summaries, creation timestamp preservation, and role tagging.
4. **Session Startup Menu:** Human-friendly startup menu with session resumption and fresh session role selection (`select_session()`).
5. **Modular Context Architecture:** Modular markdown prompts in `context/` (`shared.md`, `engineer.md`, `python_tutor.md`).
6. **Defensive File I/O:** Strict UTF-8 encodings across all reads/writes; EAFP missing file handling; corrupted JSON recovery.
7. **Multi-Type Logging:** `agent.log` capturing Pydantic models, raw strings, and error payloads without `AttributeError`.
8. **Self-Healing Session Recovery:** Active recovery for Google ancestor chain depth limits (~25-30 turns) and 404 unresolvable sessions with zero data loss in `sessions.json`.
9. **Automated Test Suite:** Comprehensive test suite (`test_main.py`) verifying I/O, persistence, encoding, and recovery logic with 10/10 passing tests.
10. **Git Version Control:** Clean git tracking with squashed commits on `master`.
11. **Environment Standardization & Cleanup:** Diagnosed Flatpak runtime (Python 3.13) vs Host (Python 3.12); pruned orphan environments (`~/agent-workspace`, `venv-312`); standardized project execution inside VSCodium's `agent-workspace`.

## Active Engineering Goals & Roadmap
1. **Universal API Exception Shield (READY TO IMPLEMENT):** Harden `main.py` recovery block to catch `Exception` (shielding internal `_gaos.BadRequestError`, `malformed_tool_call` JSON glitches, and connection drops) using `err_code = getattr(e, "code", getattr(e, "status_code", 400))`.
2. **Graceful `Ctrl+C` Handling:** Intercept `KeyboardInterrupt` in `get_user_input()` to confirm exit (`[y/N]`) and safely invoke `save_session()`.
3. **Automated Live Compaction Pipeline:** Periodic state distillation into context memory to bridge ephemeral Google sessions with persistent disk context.
4. **Codebase Modularization:** Refactor `main.py` into dedicated modules (`sandbox/`, `session/`, `logger/`, `cli/`).
5. **Model Orchestrator:** Intelligent router directing prompts to specialized agents (engineer, tutor, reviewer).
6. **GitHub-Style Code Review:** Automated PR-style reviews, inline annotations, and quality linting.
