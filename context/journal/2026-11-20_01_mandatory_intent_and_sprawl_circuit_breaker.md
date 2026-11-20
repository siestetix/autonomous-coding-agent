# Session Journal: Mandatory Intent, Sprawl Circuit Breaker & Sprint Completion
**Date**: 2026-11-20
**Branch**: `feat/token-guardrails`

## 1. What Was Implemented
- **Mandatory `intent` Parameter**:
  - Added `intent: str` property to `read_file`, `write_file`, `patch_file`, and `execute_python_code` schemas, marked as `required`.
  - Updated handler signatures in `tools.py` with `intent: str = ""` default parameter to support clean dispatch.
  - Added CLI logging in `main.py` displaying stated `[INTENT]` for every requested tool invocation.
- **Turn-Scoped `CircuitBreaker` (Dynamic Read Escalation)**:
  - Built `CircuitBreaker` class in `tools.py` initialized and reset per user prompt turn.
  - Implemented dynamic Tier 2 escalation (`should_escalate_read`): The first 2 reads per turn run as Tier 1 (auto-approved); starting from the 3rd read, `read_file` is dynamically promoted to Tier 2 (HitL confirmation required) to halt speculative codebase sprawl.
  - Implemented loop detection (`detect_identical_call_loop`): Consecutive identical tool calls with matching functional arguments are detected and autonomously halted with a synthetic directive returned to the model.
- **Hardened Patch Preview & Early-Abort Guard**:
  - Added empty/whitespace `search_block` validation in `main.py` early-abort guard.
  - Integrated safe regex-based ANSI escape sequence stripping (`re.sub(r'\x1b\[[0-9;]*m', '', body)`) to ensure preview error/warning messages reliably trigger auto-rejection without interrupting the operator.
- **Documentation & Sprint Graduation**:
  - Recorded Milestone 23 in `docs/milestones.md`.
  - Retired completed backlog items in `docs/backlog.md`.
  - Updated `context/project_memory.md` architectural invariants and marked sprint complete in `context/scratchpad.md`.
- **Test Suite Coverage**:
  - Expanded `tests/test_tools.py` with `TestCircuitBreakerAndIntentGuardrails` verifying schemas, read budget escalation, reset lifecycle, and identical loop tripping.
  - Expanded `tests/test_main.py` testing patch validation guard discrimination.

## 2. Architectural Decisions & Key Insights
- **Speculative Sprawl vs. Identical Call Loops**: The primary failure mode observed with LLM file reading is exploratory browsing/wandering across different files, rather than repeating the exact same call. Dynamic Tier 2 escalation after 2 free reads effectively caps rabbit holes by putting the human in the loop for extended browsing without sacrificing autonomy on routine 1–2 file inspections.
- **Deterministic Argument Canonicalization**: Functional arguments are sorted and compared excluding `intent` so that models varying only the explanation text on identical calls are still caught by loop detection.
- **ANSI Code Resilience**: Visual previews colorized with ANSI escape codes require regex normalization before checking for prefix markers like `--- Error:`.

## 3. Next Steps (Handoff)
- Sprint `feat/token-guardrails` is complete and ready for merge into `master`.
- Run Sprint Planning for the next development cycle.
