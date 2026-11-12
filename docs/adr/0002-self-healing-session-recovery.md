# 2. Self-Healing Session Recovery for Cloud LLM State Limits

Date: 2026-10-30

## Status

Accepted

## Context

The Google GenAI Interactions API maintains stateful conversation context using parent-child interaction pointers (`previous_interaction_id`). This model introduces critical cloud-level boundaries:

1. **Ancestor Chain Depth Limit:** When a conversation chain reaches approximately 25-30 consecutive interaction turns, the API rejects further chaining with an HTTP 400 error (`BadRequestError: Conversation ancestor chain exceeds depth limit`).
2. **Session Expiration:** Server-side sessions expire or become unresolvable after periods of inactivity, returning HTTP 404 when attempting to append subsequent turns.
3. **Data Loss Risk:** Naive exception handling terminates the process, destroying the session record and losing all conversational progress.

## Decision

We implemented an active self-healing recovery engine within the primary interaction loop in `main.py`.

The engine enforces precise boolean discrimination to isolate genuine infrastructure boundaries from regular tool errors:
* **Ancestor Depth Boundary:** `err_code == 400 and "ancestor" in err_msg` (strictly distinguishes chain limits from malformed tool call 400 errors).
* **Unresolvable Session:** `err_code == 404 and (resumed_session_id or interaction is not None)`.

Upon boundary detection:
1. The engine preserves the persistent `session_record_id`, ensuring the existing row in `sessions.json` is updated upon exit without creating fragmented records.
2. It resets the stale pointer (`resumed_session_id = None`) and instantiates a clean root interaction turn initialized with active role instructions (`load_context(active_role)`), zero temperature, and full tool schemas.
3. The user's pending prompt is automatically submitted to the fresh interaction without interruption.

## Consequences

### Positive
* **Session Continuity:** The CLI never crashes from cloud depth walls or expired interaction IDs.
* **Persistent Identity:** `sessions.json` retains unbroken session timestamps, role tags, and automatic exit summaries.
* **Fault Isolation:** Distinguishes infrastructure boundaries from syntax or schema errors, preventing false resets.

### Negative / Trade-offs
* **Context Truncation:** Intermediate conversational turns prior to the reset are pruned from the immediate model context window (motivating our future live context compaction pipeline).
