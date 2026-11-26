# Foundational Implementation Milestones

This document records the chronological feature milestones delivered during the platform's development.

## Completed Milestones (1–24)

1. **Execution Sandbox:** Podman + gVisor (`runsc`) kernel-isolated container execution (`--read-only`, `--network none`, 64MB tmpfs at `/tmp`).
2. **Human-in-the-Loop Gate:** Mandatory 3-digit line-numbered preview (`{i:3d}`) and explicit `[y/N]` approval gate for all sandbox executions.
3. **Session Persistence:** `sessions.json` persistence with 140-char exit summaries, creation timestamp preservation, and role tagging.
4. **Session Startup Menu:** Human-friendly startup menu with session resumption and fresh session role selection (`select_session()`).
5. **Modular Context Architecture:** Modular markdown prompts in `context/` (`shared.md`, `engineer.md`, `python_tutor.md`).
6. **Defensive File I/O:** Strict UTF-8 encodings across all reads/writes; EAFP missing file handling; corrupted JSON recovery.
7. **Multi-Type Logging:** `agent.log` capturing Pydantic models, raw strings, and error payloads without `AttributeError`.
8. **Self-Healing Session Recovery:** Active recovery for Google ancestor chain depth limits (~25-30 turns) and 404 unresolvable sessions with zero data loss in `sessions.json`.
9. **Automated Test Suite:** Comprehensive test suite (`test_main.py`) verifying I/O, persistence, encoding, and recovery logic with passing tests.
10. **Git Version Control:** Clean git tracking with squashed commits on `master`.
11. **Environment Standardization:** Diagnosed Flatpak runtime (Python 3.13) vs Host (Python 3.12); standardized execution inside VSCodium's `agent-workspace`.
12. **Universal API Exception Shield:** Hardened `main.py` interaction creation with `Exception as e` and dynamic `err_code` extraction, shielding against internal `_gaos.BadRequestError`, `malformed_tool_call`, and socket errors.
13. **Git Feature Branch Workflow:** Standardized `feat/<name>` branch isolation with mandatory unit test verification prior to merging to `master`.
14. **Graceful `Ctrl+C` Handling:** Non-destructive draft protection in `get_user_input()`, terminal copy shortcut reminders (`Ctrl+Shift+C`), and confirmation gates on interrupts during execution with safe session persistence.
15. **CI/CD Pre-Commit Quality Gate:** Automated pre-commit hook in tracked `.githooks/` executing full test suite before every commit; dynamic interpreter discovery and repo root resolution.
16. **Advanced Read Tools & Security Perimeter:** Modular `tools.py` with `@dataclass Tool`, `TOOL_REGISTRY`, dynamic schemas, and `_resolve_path()` protecting against directory traversal, symlink escapes, and prefix collisions. Tier 1 auto-approved tools (`read_file`, `list_directory`), Tier 2 HitL steering (reject with instructions), and dedicated mirror test suite (`test_tools.py`).
17. **Full Codebase & Test Suite Modularization:** Decoupled monolithic `main.py` into dedicated modules (`config.py`, `logger.py`, `session.py`, `context.py`, `cli.py`), leaving `main.py` as a lean coordinator. Reorganized test suite into 1-to-1 mirror files inside a dedicated `tests/` package.
18. **Deterministic File Modification & Visual Diff Gate:** Built atomic `write_file` and surgical `patch_file` with strict uniqueness validation (multi-match ambiguity defense). Integrated colorized `git diff` previews (`diff_utils.py`) into a DRY Tier 2 HitL approval gate in `main.py`. Comprehensive mirror test suite.
19. **Smart Preview Guard & Auto-Rejection:** Added empty `search_block` validation to `diff_utils.py` and an intelligent early-abort guard in `main.py` that automatically rejects doomed patches without interrupting the user.
20. **Secure Credential Resolution:** Integrated automatic Linux FreeDesktop Secret Service (`secret-tool`) lookup and `.env` fallback in `config.py` using short-circuit fallback chains.
21. **Architecture Decision Records (ADRs):** Established standard repository in `docs/adr/` with `template.md` and foundational records documenting system architecture and governance.
22. **Hierarchical Memory Architecture & Workspace Separation:** Established the 4-tier memory hierarchy (ADR-0009), decoupled the agent engine from target project workspaces, implemented dynamic workspace path resolution in `config.py`, working memory loading in `context.py`, and initialized episodic session journal directory.
23. **Token Conservation Guardrails, Mandatory Intent & Sprawl Circuit Breaker:** Implemented dynamic Tier 2 approval for context files, logs, and git internals; enforced 100-line read slicing limits on `read_file`; added mandatory `intent` schemas across tool invocations; built turn-scoped `CircuitBreaker` with dynamic Tier 2 read sprawl escalation (budget of 2 free reads per turn) and identical call loop detection (`detect_identical_call_loop`); and hardened patch preview against empty search blocks.
24. **Vendor-Agnostic Model Tiers, Gemini 4 Migration & Test Hardening:** Added frozen `@dataclass ModelRegistry` in `config.py` with `BASIC` (`gemini-4-hydrogen`), `MEDIUM` (`gemini-4-neon`), `ADVANCED` (`gemini-4-carbon`), and `LIGHTWEIGHT` (`gemini-3.5-flash-lite`) tiers plus environment overrides; migrated `main.py` and `session.py` to `BASIC_MODEL` while removing deprecated `temperature` parameters; hardened `main.py` against null `interaction.steps` and null/missing `output_text`; decoupled `session.py` from runtime `google-genai` imports (`from __future__ import annotations` + `TYPE_CHECKING`); and expanded unit test coverage across `test_config.py`, `test_session.py`, and `test_main.py` (`89` passing tests).
