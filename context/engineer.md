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
16. **Advanced Read Tools & Security Perimeter:** Modular `tools.py` with `@dataclass Tool`, `TOOL_REGISTRY`, dynamic schemas, and `_resolve_path()` protecting against directory traversal, symlink escapes, and prefix collisions. Tier 1 auto-approved tools (`read_file`, `list_directory`), Tier 2 HitL steering (reject with instructions), and dedicated 27-test suite (`test_tools.py`).
17. **Full Codebase & Test Suite Modularization:** Decoupled monolithic `main.py` into dedicated modules (`config.py`, `logger.py`, `session.py`, `context.py`, `cli.py`), leaving `main.py` as a lean coordinator. Reorganized test suite into 1-to-1 mirror files inside a dedicated `tests/` package.
18. **Deterministic File Modification & Visual Diff Gate:** Built atomic `write_file` and surgical `patch_file` with strict uniqueness validation (multi-match ambiguity defense). Integrated colorized `git diff` previews (`diff_utils.py`) into a DRY Tier 2 HitL approval gate in `main.py`. Comprehensive 57-test suite across 7 mirror test modules.
19. **Smart Preview Guard & Auto-Rejection:** Added empty `search_block` validation to `diff_utils.py` and an intelligent early-abort guard in `main.py` that automatically rejects doomed patches without interrupting the user. Total 62 unit tests across 7 test modules.
20. **Secure Credential Resolution:** Integrated automatic Linux FreeDesktop Secret Service (`secret-tool`) lookup and `.env` fallback in `config.py` using short-circuit fallback chains. Total 66 unit tests.
21. **Architecture Decision Records (ADRs):** Established standard repository in `docs/adr/` with `template.md` and 8 foundational records documenting gVisor isolation, session recovery, quality gates, path perimeter, tiered permissions, DAG modularity, atomic/surgical modifications, and Linux keyring resolution.

## Current Sprint: First-Class Git Integration (`feat/git-integration`)
- **Active Branch:** `master` (Ready to merge `feat/adr-system` and branch `feat/git-integration`)
- **Objective:** Auto-commit per tool run, instant `/undo` rollback command, and GitHub remote backup sync.

## Active Engineering Goals & Backlog
1. **First-Class Git Integration (`/undo` & Remote Sync):** Auto-commit per tool run, instant `/undo` rollback command, and GitHub remote backup sync.
2. **Air-Gapped Documentation Fetcher (`fetch_docs`):** Read-only host-level web docs tool while preserving strict `--network none` in gVisor sandbox.
3. **General Sandboxed Shell (`run_command`):** Expand gVisor sandbox from python-only to general bash execution (`unittest`, linters, package inspection).
4. **API Prompt Caching:** Leverage Gemini Context Caching for 75-90% token cost reduction on static system prompts and tools.
5. **Intent Transparency & Steerability:** Structured `[INTENT]` planning blocks declared before tool execution.
6. **Automated Live Compaction Pipeline:** Periodic state distillation into context memory to bridge ephemeral Google sessions with persistent disk context.
7. **The Repo Map (AST Symbol Graph):** Condensed codebase symbol outline using Python's `ast` module for instant whole-repo awareness.
8. **SQLite State Backend (`agent.db`):** Migrate `sessions.json` and `agent.log` to transactional embedded SQLite using standard `sqlite3`.
9. **Model Orchestrator:** Intelligent multi-agent router directing tasks across specialized personas (Planner, Coder, Reviewer).
10. **Automated Pre-Diff Linting:** Run local linters (`ruff`/`black`) before generating diff previews to eliminate whitespace noise.
11. **Harden Preview Guard against Doomed Patches:** Fix the gap where `diff_utils.generate_diff()` warns `search_block not found` but `main.py` still surfaces an empty diff approval prompt to the operator. Ensure it aborts internally and returns an error immediately to the agent.
