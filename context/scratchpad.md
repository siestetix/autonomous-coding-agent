# Active Working Scratchpad

**Current Sprint:** `feat/context-compaction`  
**Status:** In-Flight / Clean Reset Pending  

---

### In-Flight Priorities & Next Actions
1. **Hard Token Guardrails (`tools.py`):**
   - Disallow `read_file` on files already loaded in system prompt (`project_memory.md`, persona, `shared.md`, `scratchpad.md`).
   - Disallow reading raw `agent.log` and `.git/` logs.
   - Enforce a maximum read slice limit of 100 lines per call.
2. **`sessions.json` Exit Bug Investigation:**
   - Trace session shutdown flow to identify why an active session ID was blanked to `""` and prompted an unexpected duplicate record.
3. **ADR-0010 (Automated Compaction Engine):**
   - Implement turn/token compaction triggers to prevent runaway context growth.

---

### Invariant Reminders
- Do NOT re-read context markdown files on startup; they are already in the system prompt.
- Keep all tool reads strictly surgical (<100 lines).
