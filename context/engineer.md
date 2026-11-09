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

## Current Sprint: Codebase Modularization (`refactor/modularize-core`)
- **Active Branch:** `refactor/modularize-core`
- **Architectural Strategy:** Decouple monolithic `main.py` into dedicated leaf and coordinator modules.
- **Status:**
  - [x] Chunk 1: Extracted `config.py` (centralized `pathlib.Path` single source of truth for workspace and data files).
  - [x] Chunk 2: Extracted `logger.py` (audit logging for Pydantic models, raw strings, and errors).
  - [x] Chunk 3: Extracted `session.py` (persistence, menu, summaries), resolved startup `Ctrl+C` crash, modularized `tests/` package, and upgraded pre-commit hook discovery.
  - [ ] Chunk 4 (NEXT UP): Extract `cli.py` (multiline input, draft protection, terminal interrupt controls).

## Active Engineering Goals & Backlog
1. **File Modification Tools (`write_file`, `edit_file`):** Add safe write capabilities with unified diff previews and Tier 2 HitL approval gates.
2. **Intent Transparency & Steerability:** Structured `[INTENT]` planning blocks declared before tool execution.
3. **Automated Live Compaction Pipeline:** Periodic state distillation into context memory to bridge ephemeral Google sessions with persistent disk context.
4. **Codebase Modularization (IN PROGRESS):** Decouple `main.py` into clean modules (`config`, `logger`, `session`, `cli`).
5. **Model Orchestrator:** Intelligent router directing prompts to specialized agents (engineer, tutor, reviewer).
6. **GitHub-Style Code Review:** Automated PR-style reviews, inline annotations, and quality linting.
7. **Startup Menu Resilience:** [COMPLETED in Chunk 3] Shielded `select_session()` against `KeyboardInterrupt` / `EOFError` with clean `sys.exit(0)`.
8. **Environment Key Persistence:** Standardize API key loading (evaluate `.env` via `python-dotenv` vs shell configuration) to avoid manual re-exports on terminal restarts.
