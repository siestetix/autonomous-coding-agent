# Engineering Backlog

This document maintains the prioritized backlog of future platform features, architectural enhancements, and tooling improvements. Read on demand during sprint planning.

---

## Sprint 1: Stabilization, Loop Refactor & Repo Hygiene

1. **[Done] Tool Execution Hardening & Main Loop Refactor (`main.py` / `tools.py`):** Catch `TypeError` on `tool.handler(**tool_args)` so unexpected/missing arguments (e.g., passing `intent` to `list_directory`) return a recoverable `function_result` instead of misreporting as `[API ERROR 400]`; fix the `break` after the first `function_call` in `main.py` so parallel tool calls execute within the same turn; preserve the last completed `interaction` on `status == "failed"` and API errors; replace substring matching on preview diff text with structured preview validation to prevent false-positive rejections on valid code/tests; and extract `main.py`'s `__main__` loop into importable functions.
2. **[Done] Complete End-to-End `main.py` Safeguard Test Suite:** Expanded `tests/test_main.py` and added `tests/test_main_safeguards.py` to exercise `CircuitBreaker` loop/read-budget escalation, preview auto-rejection, HitL `y`/`n`/feedback branches, batched parallel tool calls, `interaction.status == "failed"` rollbacks, HTTP 400/404 recovery, interaction-scoped `system_instruction`/`tools` persistence, and `KeyboardInterrupt` confirmation.
3. **Investigate `sessions.json` Exit Anomaly:** Fix bug during session shutdown where an active session ID is cleared and causes duplicate session record creation in `sessions.json`.
4. **GitHub Release Audit & Repository Prep:** Audit `.gitignore` and tracked/untracked state files (`agent.log`, `sessions.json`, `.env` safety), add `README.md`, dependency manifest (`requirements.txt` or `pyproject.toml`), and `LICENSE`, and clean up stale branches (e.g., `feat/model-tier-config`) before pushing to GitHub.

---

## Sprint 2: High-Impact Core Capabilities

5. **Automated Live Compaction Pipeline (ADR-0010):** Periodic state distillation into project memory and session journals to bridge ephemeral model interaction turns with persistent disk context.
6. **Manual Context Compaction & Chain Reset (`/compact`):** Allow the operator to trigger context/scratchpad distillation and cut the active `previous_interaction_id` chain mid-session, starting a fresh interaction loaded with updated context without restarting the CLI process.
7. **API Request Progress Indicator & Timeout Guard:** Display a status message/progress indicator immediately after user input submission and configure an explicit HTTP request timeout so stalled API calls fail fast and are clearly distinguishable from waiting on stdin.
8. **Log Rotation & Retention Management (`logger.py`):** Cap `agent.log` growth via size-based log rotation (`RotatingFileHandler` or rolling per-session logs with configurable max size and backup count) before logs grow unbounded on disk.
9. **General Sandboxed Shell (`run_command`):** Expand gVisor sandbox from python-only to general bash execution (`unittest`, linters, package inspection).
10. **First-Class Git Integration (`/undo` & Remote Sync):** Auto-commit per tool run, instant `/undo` rollback command, and GitHub remote backup sync.

---

## Later / Deferred Enhancements

11. **Rich Multiline CLI Input Editing (`prompt_toolkit`):** Upgrade `cli.get_user_input()` to support full single- and multi-line cursor navigation (left/right/up/down arrows, editing previous lines in a draft, input history) instead of line-buffered stdin.
12. **API Prompt Caching:** Leverage Gemini Context Caching for 75-90% token cost reduction on static system prompts and tools.
13. **The Repo Map (AST Symbol Graph):** Condensed codebase symbol outline using Python's `ast` module for instant whole-repo awareness.
14. **Automated Pre-Diff Linting:** Run local linters (`ruff`/`black`) before generating diff previews to eliminate whitespace noise.
15. **Air-Gapped Documentation Fetcher (`fetch_docs`):** Read-only host-level web docs tool while preserving strict `--network none` in gVisor sandbox.
16. **SQLite State Backend (`agent.db`):** Migrate `sessions.json` and `agent.log` to transactional embedded SQLite using standard `sqlite3`.
17. **Model Orchestrator:** Intelligent multi-agent router directing tasks across specialized personas (Planner, Coder, Reviewer).
