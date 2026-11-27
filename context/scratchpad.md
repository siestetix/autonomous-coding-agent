# Active Working Scratchpad

## Current Sprint State (Sprint 1 In Progress)
- **Branch**: `feat/loop-refactor-tool-hardening`
- [x] Reordered `docs/backlog.md` into Sprint 1 (`#1`–`#4`), Sprint 2 (`#5`–`#7`), and Later (`#8`–`#13`).
- [ ] `#1` Tool Execution Hardening & Main Loop Refactor (`main.py` / `tools.py`).
  - [x] Structured preview validation (`diff_utils.generate_patch_diff` -> `(diff_text, error)`, `cli.ToolPreview` / `cli.build_tool_preview`, `main.py` checking `preview.error`, and updated tests in `tests/test_diff_utils.py`, `tests/test_cli.py`, `tests/test_main.py`).
  - [ ] Catch `TypeError` via `Tool.execute()` in `tools.py` + wire into `main.py` (+ add regression tests).
  - [ ] Remove `break` after first `function_call` in `main.py` to support parallel tool calls.
  - [ ] Extract `main.py`'s `__main__` loop into importable functions.
- [ ] `#2` Complete End-to-End `main.py` Safeguard Test Suite (`tests/test_main.py`).
- [ ] `#3` Investigate `sessions.json` Exit Anomaly.
- [ ] `#4` GitHub Release Audit & Repository Prep.

## Technical Working Notes
- Observed `#1` live in `main.py`: parallel `function_call` items in a single turn are dropped after the first call due to a `break` statement.
- `agent.log` is currently ~7.7 MB (`7754.3 KB`); `.gitignore` and runtime artifact cleanup are tracked in `#4`.
- Squashed `cli.format_tool_preview` into `cli.build_tool_preview` returning `ToolPreview(title, body, error)`.

## Immediate Next Step
- Restart agent so the running process picks up the updated `main.py`, commit structured preview validation, then add `Tool.execute()` in `tools.py` & `main.py` (plus regression tests for diff error-text false positives and `TypeError` recovery).
