# Session Journal: Interaction-Scoped Parameter Fix & Safeguard Test Suite
**Date**: 2026-12-03
**Branch**: `feat/loop-refactor-tool-hardening`

## 1. What Was Implemented
- **Interaction-Scoped Parameter Fix (`main.py`):**
  - Diagnosed root cause of missing tool declarations and system instructions on resumed sessions, follow-up user turns, and multi-step tool loops: Google's Interactions API `previous_interaction_id` preserves conversation history only, while `tools`, `system_instruction`, and `generation_config` are scoped per interaction.
  - Threaded optional `active_role: str | None = None` through `complete_interaction_turn` and `run_tool_loop` (preserving backward compatibility with 3-argument test calls).
  - Centralized all 5 `client.interactions.create(...)` call sites (`NEW_SESSION_START`, `RESUMED_SESSION_START`, `USER_INTERACTION`, `TOOL_RESULT_INTERACTION`, and ancestor/404 recovery) into `create_model_interaction(...)` so `model`, `tools`, and `system_instruction` are consistently attached.
- **Safeguard & Regression Test Suite (`tests/test_main.py`, `tests/test_main_safeguards.py`):**
  - Added `TestInteractionScopedParameters` to `tests/test_main.py` verifying `system_instruction` and `tools` on `RESUMED_SESSION_START`, `USER_INTERACTION`, and `TOOL_RESULT_INTERACTION`.
  - Fixed `_run_main_session` in `tests/test_main.py` to skip `importlib.util.find_spec("google")` when `sys.modules["google"]` is already a `__spec__ = None` test stub in minimal containers.
  - Created `tests/test_main_safeguards.py` (`TestToolSafeguardsAndInterrupts`) covering Tier 2 `y`/`n`/empty/feedback approvals, unrecognized tools, structured `preview.error` auto-abort, `CircuitBreaker` identical-call loop tripping, `CircuitBreaker` read-budget escalation, and `KeyboardInterrupt` cancel/confirm-save-exit.
  - Verified full test suite (`121` tests) passing in both the gVisor sandbox and host Python environment.

## 2. Architectural Decisions & Memory Invariants
- **Interaction-Scoped Parameters Invariant:** All `client.interactions.create` calls in `main.py` must route through `create_model_interaction(...)` rather than duplicating keyword arguments across turn/loop/recovery branches, ensuring `tools` and `system_instruction` are never omitted on chained interactions.
- **Test Modularization by Concern (`test_main_*.py`):** Split coordinator safeguard tests (`TestToolSafeguardsAndInterrupts`) into `tests/test_main_safeguards.py` rather than growing `tests/test_main.py` past ~900 lines, keeping API/turn/recovery tests separate from HitL/circuit-breaker/interrupt tests while preserving automatic `unittest discover` execution.
- **Minimal-Container `google` Stub Safety:** When running in containers without `google-genai`, any guard checking `importlib.util.find_spec("google")` must verify `sys.modules.get("google").__spec__` is not `None` (and short-circuit if `"google.genai"` is already stubbed) to avoid `ValueError: google.__spec__ is None`.

## 3. Next Steps (Handoff)
1. Commit the `#2` test suite, `create_model_interaction` fix, and session journal on `feat/loop-refactor-tool-hardening`.
2. Investigate Sprint 1 **Task `#3`** (`sessions.json` exit anomaly) and verify `session.generate_summary` edge cases (`output_text is None`).
3. Complete Sprint 1 **Task `#4`** (GitHub release audit & repo prep) and sync `context/project_memory.md` at Sprint 1 wrap-up.
