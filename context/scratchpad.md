# Active Working Scratchpad

## Current Sprint State (Completed)
- **Branch**: `feat/token-guardrails`
- [x] Dynamic Tier 2 approval for context markdowns, logs, journals, and git internals.
- [x] Maximum read slice limit (100 lines) with auto-capping on `read_file`.
- [x] Mandatory `intent` parameter and sprawl circuit breaker (`CircuitBreaker`).

## Technical Working Notes
- Auto-capping chosen over hard error on `read_file` to eliminate wasted LLM round-trips while strictly bounding context consumption.
- Dynamic Tier 2 approval (`_read_file_requires_approval`) gates context files, raw logs, journals, and `.git/` while keeping regular source code and docs auto-approved.

- Option B `CircuitBreaker` enforces 2 free reads per turn, dynamically elevating subsequent reads to Tier 2 (HitL approval) to prevent speculative sprawl.
- Identical consecutive calls detected via `detect_identical_call_loop` and halted autonomously.
- Early-abort guard in `main.py` detects empty `search_block` in `patch_file` and regex-cleans ANSI escapes.

## Immediate Next Step
- Sprint completed. Merge `feat/token-guardrails` into `master`. Next priority: Investigate `sessions.json` exit anomaly.
