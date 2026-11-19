# Active Working Scratchpad

## Current Sprint State
- **Branch**: `feat/token-guardrails`
- [x] Dynamic Tier 2 approval for context markdowns, logs, journals, and git internals.
- [x] Maximum read slice limit (100 lines) with auto-capping on `read_file`.
- [ ] Mandatory `intent` parameter and repetitive-call circuit breaker.
- [ ] Session exit bug investigation in `session.py`.

## Technical Working Notes
- Auto-capping chosen over hard error on `read_file` to eliminate wasted LLM round-trips while strictly bounding context consumption.
- Dynamic Tier 2 approval (`_read_file_requires_approval`) gates context files, raw logs, journals, and `.git/` while keeping regular source code and docs auto-approved.

## Immediate Next Step
- Implement the INTENT feature:
  - Add mandatory `intent: str` parameter to tool schemas (`read_file`, `write_file`, `patch_file`, `execute_python_code`).
  - Add repetitive-intent loop detection in the agent execution loop (`main.py`).
  - Add unit test coverage in `tests/test_tools.py`.
