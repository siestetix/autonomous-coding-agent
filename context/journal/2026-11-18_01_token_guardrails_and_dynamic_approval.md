# Session Journal: 2026-11-18 Session 01 - Token Guardrails & Dynamic Two-Tier Tool Access Control

**Date:** 2026-11-18
**Sprint:** `feat/token-guardrails`
**Status:** Implemented & Verified

---

## 1. Context & Objectives
Following the context explosion in the previous session (reaching 112k tokens due to autonomous chaining of file reads), this session implemented physical architectural guardrails to prevent token flooding and establish strict file access boundaries:
1. Eliminate autonomous reads of files already injected into system prompt instructions or irrelevant role personas by routing them to Tier 2 approval, preventing unconstrained chaining while preserving surgical read access for patch preparation.
2. Subject high-token, sensitive audit files (logs, journals, git internals) to Tier 2 Human-in-the-Loop approval.
3. Establish operator preview and fail-fast early abort for non-existent files.

---

## 2. Technical Architecture & Implementations

### A. Dynamic Context & Persona Discovery (`context.py`)
- **Dynamic Context Discovery (`context.py`):** Added `get_blocked_context_files()` which scans `CONTEXT_DIR` for all markdown instruction, memory, scratchpad, and persona files (`context/*.md`). This dynamically covers all personas (e.g. `engineer.md`, `python_tutor.md`) and system files without hardcoding filenames.
- **Avoiding Over-Gating:** Rather than an inflexible programmatic ban (which would blind the agent when inspecting exact lines to prepare `patch_file` search blocks), context files route to the Tier 2 HitL approval gate. Autonomous chaining is stopped dead, while legitimate surgical reads remain accessible upon operator confirmation.

### B. Dynamic Two-Tier Approval Gate (`Tool.is_approval_required`)
- **Polymorphic Tool Approval Policy (`tools.py`):** Extended `Tool.requires_approval` from a static `bool` to `bool | Callable[[dict], bool]`, with helper method `is_approval_required(args)`.
- **Read Approval Predicate (`_read_file_requires_approval`):**
  - Routine code/documentation reads evaluate to `False` and execute automatically (Tier 1).
  - Target files matching `*.log` (including `agent.log`), residing under `context/journal/`, inside `.git/`, or matching system context markdowns (`context/*.md`) evaluate to `True` and dynamically require explicit Tier 2 human approval.
- **Agent Loop Routing (`main.py`):** Routed approval check through `tool.is_approval_required(tool_args)`.

### C. Visual Preview & Early-Abort Guard (`diff_utils.py` & `cli.py`)
- **Safe Line Counting (`diff_utils.py`):** Added `get_file_line_count(path)` using `errors="replace"` to safely count lines without crashing on malformed or binary byte sequences.
- **CLI Preview (`cli.py`):** `format_tool_preview("read_file")` displays the target path, total line count in file, and requested line slice.
- **Early-Abort Guard Integration:** If the requested file does not exist, preview returns an error header (`--- Error: File '...' not found ---`) which `main.py` detects to abort execution immediately without prompting the human operator.

### D. Unit Test Suite Hermeticity
- Added comprehensive unit tests in `tests/test_tools.py` covering:
  - Auto-approval (Tier 1) vs approval-gating (Tier 2) across regular files, context markdowns, logs, journals, and git internals.
- Enforced test isolation discipline: eliminated `exist_ok=True` on test directory setup to guarantee fail-fast detection of test leakage.

---

## 3. Test Suite Verification
All 54 tests across the system passed cleanly:
- `tests/test_tools.py`: 41 passed (100%)
- `tests/test_context.py`: 3 passed (100%)
- `tests/test_diff_utils.py`: 5 passed (100%)
- `tests/test_cli.py`: 5 passed (100%)

---

## 4. Next Priorities
1. **Read Slice Clamping:** Enforce a hard ceiling of 100 lines per call in `tools.py::read_file`.
2. **INTENT Feature Implementation:** Introduce explicit intent declaration (either as a mandatory tool parameter or agent loop deliberation step).
3. **Session Exit Bug Investigation (Backlog Item #12):** Formulate isolated reproduction harness for `sessions.json` shutdown behavior.
