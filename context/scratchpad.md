# Active Working Scratchpad

## Current Sprint State (Sprint 1 Planned)
- **Branch**: `master` (create `feat/` branch when starting `#1`)
- [x] Reordered `docs/backlog.md` into Sprint 1 (`#1`–`#4`), Sprint 2 (`#5`–`#7`), and Later (`#8`–`#13`).
- [ ] `#1` Tool Execution Hardening & Main Loop Refactor (`main.py` / `tools.py`).
- [ ] `#2` Complete End-to-End `main.py` Safeguard Test Suite (`tests/test_main.py`).
- [ ] `#3` Investigate `sessions.json` Exit Anomaly.
- [ ] `#4` GitHub Release Audit & Repository Prep.

## Technical Working Notes
- Observed `#1` live in `main.py`: parallel `function_call` items in a single turn are dropped after the first call due to a `break` statement.
- `agent.log` is currently ~7.7 MB (`7754.3 KB`); `.gitignore` and runtime artifact cleanup are tracked in `#4`.
- Baseline test suite: `89` passing tests (`tests/`).

## Immediate Next Step
- Start Sprint 1 `#1` on a new `feat/` branch: inspect `main.py` and `tools.py` to fix the `break` dropping parallel tool calls, catch `TypeError` on `tool.handler(**tool_args)`, replace diff-substring preview matching, and extract `__main__` into importable functions.
