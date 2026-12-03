# Active Working Scratchpad

## Current Sprint State (Sprint 1 In Progress)
- **Branch**: `feat/loop-refactor-tool-hardening`
- [x] Reordered `docs/backlog.md` into Sprint 1 (`#1`–`#4`), Sprint 2 (`#5`–`#7`), and Later (`#8`–`#13`).
- [x] `#1` Tool Execution Hardening & Main Loop Refactor (`main.py` / `tools.py`).
  - [x] Structured preview validation (`diff_utils.generate_patch_diff` -> `(diff_text, error)`, `cli.ToolPreview` / `cli.build_tool_preview`, `main.py` checking `preview.error`, and updated tests).
  - [x] Catch `TypeError` via `Tool.execute()` in `tools.py` + wire into `main.py` (+ regression tests).
  - [x] Preserve last completed `interaction` on `status == "failed"` / API errors (staging via `turn_interaction`, mid-turn rollback notice, clearing dead chain pointers on ancestor/404 recovery).
  - [x] Remove `break` after first `function_call` in `main.py` to support batched sequential parallel tool calls.
  - [x] Extract `main.py`'s `__main__` loop into typed, importable functions (`classify_api_error`, `handle_failed_interaction`, `execute_tool_step`, `run_tool_loop`, `complete_interaction_turn`, `create_user_interaction`, `process_turn`, `save_current_session`, `run_agent`) with module-level imports.
  - [x] Fixed `previous_interaction_id` parameter loss by centralizing all 5 `client.interactions.create` calls into `create_model_interaction` (preserving `system_instruction` and `tools` on resumed, follow-up, and tool-result turns).
- [x] `#2` Complete End-to-End `main.py` Safeguard Test Suite (`tests/test_main.py` & `tests/test_main_safeguards.py`).
  - [x] Patch 1: Direct `import main`, real `main.classify_api_error` tests, and `TestFailedInteractionRollback`.
  - [x] Patch 2: `TestParallelToolCalls` and `TestSessionAndAncestorRecovery`.
  - [x] Patch 3: `TestInteractionScopedParameters` in `tests/test_main.py` and `TestToolSafeguardsAndInterrupts` in `tests/test_main_safeguards.py` (`121` passing tests in sandbox).
- [ ] `#3` Investigate `sessions.json` Exit Anomaly.
- [ ] `#4` GitHub Release Audit & Repository Prep.

## Technical Working Notes
- `main.py` (`create_model_interaction` fix), `tests/test_main.py`, `tests/test_main_safeguards.py`, `docs/backlog.md`, and `context/scratchpad.md` are ready to commit on `feat/loop-refactor-tool-hardening`.
- `previous_interaction_id` only preserves history—`tools`, `system_instruction`, and `generation_config` are interaction-scoped and must be passed on every `interactions.create` call.
- `agent.log` is currently ~9.0 MB (`9055.0 KB`); `.gitignore` and runtime artifact cleanup are tracked in `#4`.
- Deferred `context/project_memory.md` sync to Sprint 1 wrap-up.

## Immediate Next Step
- Run `python -m unittest discover -s tests -v` on the host, commit `#2` + `create_model_interaction` fix, and investigate `#3` (`sessions.json` exit anomaly).
