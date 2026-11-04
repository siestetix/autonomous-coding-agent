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
9. **Automated Test Suite:** Comprehensive test suite (`test_main.py`) verifying I/O, persistence, encoding, and recovery logic with 13/13 passing tests.
10. **Git Version Control:** Clean git tracking with squashed commits on `master`.
11. **Environment Standardization:** Diagnosed Flatpak runtime (Python 3.13) vs Host (Python 3.12); standardized execution inside VSCodium's `agent-workspace`.
12. **Universal API Exception Shield:** Hardened `main.py` interaction creation with `Exception as e` and dynamic `err_code` extraction, shielding against internal `_gaos.BadRequestError`, `malformed_tool_call`, and socket errors.
13. **Git Feature Branch Workflow:** Standardized `feat/<name>` branch isolation with mandatory unit test verification prior to merging to `master`.
14. **Graceful `Ctrl+C` Handling:** Non-destructive draft protection in `get_user_input()`, terminal copy shortcut reminders (`Ctrl+Shift+C`), and confirmation gates on interrupts during execution with safe session persistence.
15. **CI/CD Pre-Commit Quality Gate:** Automated pre-commit hook in tracked `.githooks/` executing full test suite before every commit; dynamic interpreter discovery and repo root resolution.

## Architecture Blueprint: Advanced Coding Agent Subsystem
- **Granular Specialized Tools:** Replace monolithic `execute_python_code` with dedicated primitives:
  - `read_file(path, start_line, end_line)` (Fast inspection without containers)
  - `edit_file(path, old_code, new_code)` (Deterministic search-and-replace / diff)
  - `list_directory(path)` & `grep_search(query)` (Codebase navigation)
  - `execute_bash(command)` (Sandboxed terminal execution)
- **Tiered Permission Model:**
  - *Tier 1 (Read-Only):* `AUTO-APPROVED` (Zero-fatigue inspection; agent reads files autonomously without asking).
  - *Tier 2 (Mutations/Writes):* `HitL GATE` (Line-numbered visual diff preview with explicit `[y/N]` confirmation).
- **Intent Transparency & Steerability:** Structured `[INTENT]` / plan block declared before tool calls to eliminate scope creep and allow human course-correction.
- **Turn & Token Compaction:** Compacting consumed tool outputs to prevent premature ancestor limit exhaustion.

## Active Engineering Goals & Backlog (Next Up)
1. **Advanced Coding Agent Implementation (NEXT SPRINT):** Implement granular tools (`read_file`, `edit_file`), tiered auto-approval, and `[INTENT]` planning blocks.
2. **Automated Live Compaction Pipeline:** Periodic state distillation into context memory to bridge ephemeral Google sessions with persistent disk context.
3. **Codebase Modularization:** Refactor `main.py` into dedicated modules (`sandbox/`, `session/`, `logger/`, `cli/`).
4. **Model Orchestrator:** Intelligent router directing prompts to specialized agents (engineer, tutor, reviewer).
5. **GitHub-Style Code Review:** Automated PR-style reviews, inline annotations, and quality linting.
