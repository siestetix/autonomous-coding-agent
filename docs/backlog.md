# Engineering Backlog

This document maintains the prioritized backlog of future platform features, architectural enhancements, and tooling improvements. Read on demand during sprint planning.

---

## Prioritized Feature Backlog

1. **Automated Live Compaction Pipeline (ADR-0010):** Periodic state distillation into project memory and session journals to bridge ephemeral model interaction turns with persistent disk context.
2. **First-Class Git Integration (`/undo` & Remote Sync):** Auto-commit per tool run, instant `/undo` rollback command, and GitHub remote backup sync.
3. **Air-Gapped Documentation Fetcher (`fetch_docs`):** Read-only host-level web docs tool while preserving strict `--network none` in gVisor sandbox.
4. **General Sandboxed Shell (`run_command`):** Expand gVisor sandbox from python-only to general bash execution (`unittest`, linters, package inspection).
5. **API Prompt Caching:** Leverage Gemini Context Caching for 75-90% token cost reduction on static system prompts and tools.
6. **The Repo Map (AST Symbol Graph):** Condensed codebase symbol outline using Python's `ast` module for instant whole-repo awareness.
7. **SQLite State Backend (`agent.db`):** Migrate `sessions.json` and `agent.log` to transactional embedded SQLite using standard `sqlite3`.
8. **Model Orchestrator:** Intelligent multi-agent router directing tasks across specialized personas (Planner, Coder, Reviewer).
9. **Automated Pre-Diff Linting:** Run local linters (`ruff`/`black`) before generating diff previews to eliminate whitespace noise.
10. **Investigate `sessions.json` Exit Anomaly:** Fix bug during session shutdown where an active session ID is cleared and causes duplicate session record creation in `sessions.json`.
