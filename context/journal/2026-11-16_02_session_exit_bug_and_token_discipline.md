# Session Journal: 2026-11-16 Session 02 - Session Exit Anomaly & Token Discipline

**Date:** 2026-11-16  
**Sprint:** `feat/context-compaction`  
**Status:** Documented & Distilled  

---

## 1. Incident Report: `sessions.json` Exit Anomaly

### Operator Observation
During the exit of the previous session (via `exit` + `Enter` + `Ctrl+D`), the operator had `sessions.json` open in the editor. Upon shutdown, two distinct changes occurred:
1. The active session's ID was wiped (became `""`) on the existing record.
2. A new session record was created and prepended at index 0.

### Technical Investigation
- `session.py::save_session()` operates on an `if original_session_id:` block. If `original_session_id` is truthy, it iterates through records to update `id`, `summary`, and `role` in-place. If no match is found, or if `original_session_id` is falsy (`None` or `""`), it enters the `else:` branch and calls `sessions.insert(0, ...)`.
- Current code does not contain an explicit assignment setting `item["id"] = ""`.
- The exact failure mode where an active record loses its ID right before or during `save_session()` remains an open edge case (e.g. potential shutdown race, `Ctrl+D` interaction with input streams, or session state mismatch).
- **Resolution:** Logged as Backlog Item #12 for dedicated reproduction and resolution.

---

## 2. Process Failure: Context Bloat & Unconstrained Reads

### Root Cause
During the initial turn of this session, the agent performed redundant reads of context files (`project_memory.md`, milestones, backlog, journal) that were already loaded into the system prompt. Subsequently, the agent attempted to inspect `agent.log` (~31,000 lines) and `.git/` logs to trace the bug, dumping massive token payloads and driving context to **112k tokens** in under 5 turns.

### Corrective Actions & Architectural Invariants
1. **Rule of Prompt Redundancy:** Markdown files injected into system instructions via `context.py::load_context()` (`shared.md`, persona, `project_memory.md`, `scratchpad.md`) must **never** be re-read on startup. Prompt context is trusted as ground truth.
2. **Log Boundary:** Raw logs (`agent.log`, git logs) must not be inspected directly via LLM reads.
3. **Hard Tool Guardrails (Backlog Item #13):**
   - Enhance `tools.py::read_file` to reject reads of prompt-injected markdown files.
   - Restrict maximum slice size to 100 lines per call.
   - Block `read_file` access to `agent.log`.
4. **Working Scratchpad:** Initialized `context/scratchpad.md` to hold active task state across resets.

---

## 3. Next Steps
- Execute a clean session restart to shed the 112k bloated interaction chain.
- Implement token conservation guardrails in `tools.py`.
- Formulate test harness to reproduce the `sessions.json` shutdown bug.
