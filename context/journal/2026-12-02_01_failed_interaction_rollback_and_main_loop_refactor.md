# Session Journal: Failed-Interaction Rollback & `main.py` Loop Refactor
**Date**: 2026-12-02
**Branch**: `feat/loop-refactor-tool-hardening`

## 1. What Was Implemented
- **Failed-Interaction State Preservation (`main.py`, committed):**
  - Fixed a live session-brick bug where a `malformed_tool_call` (`status == "failed"`) overwrote `interaction` before status validation, causing all subsequent turns to fail permanently with HTTP 400 (`Cannot continue from an incomplete or in-progress interaction`).
  - Staged in-flight turn responses in `turn_interaction` and checked `status == "failed"` across user turns, tool-result turns, and recovery turns.
  - Cleared dead chain pointers (`interaction = None`, `resumed_session_id = None`) immediately before attempting HTTP 400 (`ancestor`) or HTTP 404 (expired session) recovery.
- **Batched Sequential Parallel Tool Calls (`main.py`, committed):**
  - Removed the `break` inside the tool step loop and moved `client.interactions.create(...)` outside the loop so all `function_call` steps in a model turn execute sequentially and return together in a single batched `function_results` list matching every `call_id` 1-to-1.
- **Main Loop Extraction (`main.py`, committed):**
  - Extracted `__main__` bottom-up into typed, importable functions: `classify_api_error`, `handle_failed_interaction`, `execute_tool_step`, `run_tool_loop`, `complete_interaction_turn`, `create_user_interaction`, `process_turn`, `save_current_session`, and `run_agent`.
  - Shared `complete_interaction_turn` across normal and recovery paths so recovered turns also execute tool calls and print `[AGENT]` output.
  - Switched to module-level imports (`import cli`, `import session`, etc.), dropped unused `errors`/`BASE_DIR` imports, added an `isinstance(tool_args, dict)` guard before `.get("intent")`, and unified session-summary output across `exit`/`quit` and `Ctrl+C` exit.
- **Safeguard Test Suite Progress (`tests/test_main.py`, Patches 1–2 applied, uncommitted):**
  - Added direct `import main` (with `google.genai` fallback stub), updated `TestRecoveryLogicConditions` to call real `main.classify_api_error`, and added `TestFailedInteractionRollback`, `TestParallelToolCalls`, and `TestSessionAndAncestorRecovery`.

## 2. Architectural Decisions & Memory Invariants
- **Completed-Interaction Invariant:** `interaction` in `run_agent()` must **only ever** hold `None` or a **completed** interaction. Committing `interaction` *after* `run_tool_loop()` finishes (rather than right after the initial user turn) ensures mid-turn tool-result failures or `Ctrl+C` interrupts never leave `interaction` stranded on an intermediate `requires_action` turn.
- **Mid-Turn Rollback Transparency:** When a tool-result API call fails mid-turn, conversation state rolls back to the last completed turn while approved local file/command changes remain on disk; `handle_failed_interaction(..., mid_turn=True)` explicitly notifies the operator.
- **Dead-Chain Invalidation on Recovery:** Unlike transient failures (where the previous `interaction` stays healthy), ancestor-limit 400 and expired-session 404 prove the prior chain pointer is permanently dead—clearing both `interaction` and `resumed_session_id` before creating `recovered_interaction` prevents a failed recovery from re-triggering the same dead ID on retry.
- **Batched Sequential Execution (Not Concurrent Threads):** Parallel `function_call` steps execute sequentially so interactive terminal approval prompts and disk mutations never interleave or race, while still satisfying Gemini's strict 1-to-1 `function_call`/`function_result` API contract in a single round-trip.
- **Module-Level Imports in `main.py`:** Referencing `cli.*`, `session.*`, `logger.*`, `context.*`, and `tools.*` through their module objects ensures mocks applied via `unittest.mock.patch.object` work consistently under both direct `import main` and `runpy.run_path`.

## 3. Next Steps (Handoff)
1. Launch a fresh session (running on the refactored `main.py`).
2. Apply **Patch 3** (`TestToolSafeguardsAndInterrupts`: Tier 2 `y`/`n`/feedback, unrecognized tool, preview-error auto-abort, `CircuitBreaker` loop/read-budget escalation, and `KeyboardInterrupt` cancel/exit) to `tests/test_main.py`, run `python -m unittest discover -s tests -v`, and commit Task `#2`.
3. Sync `context/project_memory.md` with the refactored `main.py` architecture and move on to Sprint 1 **Task `#3`** (`sessions.json` exit anomaly).
