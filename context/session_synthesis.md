# Current Session Synthesis & State Recovery

## Architecture & System State
- **Root Directory:** Current directory (`BASE_DIR`) mapped directly to `/workspace` via gVisor (`runsc`) + Podman container (`--read-only`, `--network none`, tmpfs on `/tmp`).
- **File Structure:**
  - `main.py`: Main CLI agent script with local execution tool.
  - `sessions.json`: Session persistence file tracking `id`, `timestamp`, `summary`, and role.
  - `agent.log`: Dedicated append-only log capturing raw API interactions.
  - `context/`: Directory containing modular prompts and memory:
    - `shared.md`: Common sandbox constraints, PEP 8 rules, HitL requirements.
    - `engineer.md`: Senior software architect role, active tasks, milestones.
    - `python_tutor.md`: Python pedagogy curriculum and teaching rules.
    - `session_synthesis.md`: State recovery, architectural milestones, and active review state.
  - `.git`: Tracking repository on `master` branch.

## Completed & Agreed Milestones
1. **Multiline CLI Input:** Uses `get_user_input()` with `Ctrl+D` / `END` submission.
2. **PEP 8 Compliance:** 4 spaces throughout codebase; no raw tabs.
3. **Session Resumption & Chaining:** Startup menu (`select_session()`) with human-friendly numbering, role display, and automatic 140-char summary generation on exit.
4. **Human-in-the-Loop (HitL):** Code preview with 3-digit line numbering (`{i:3d}`) and explicit `[y/N]` approval prompt before executing any sandbox code.
5. **Context Infrastructure:** Modular `context/` markdown files separated from the conversational transcript.
6. **Agreed Function Implementations:**
   - `load_context(role)`: Uses idiomatic EAFP loop over `["shared.md", f"{role}.md"]`, ignores `FileNotFoundError`, warns on read error, joins with `"\n\n".join(parts)`.
   - `load_sessions()`: Distinguishes between silent expected `FileNotFoundError` (returns `[]`) and explicit `json.JSONDecodeError` warning to prevent silent data loss.

## Incident Report: Ancestor Chain Limit & Mitigation
- **Mechanism:** Google Interactions API has a server-side chain depth limit (~25–30 turns), triggering `ClientError: 400 Bad Request` ("Conversation ancestor chain exceeds maximum validation depth").
- **Crucial Rule on Tool Calls:** Each tool call adds 2 turns (call + tool result) to the server-side chain.
- **Operating Policy:** The agent must **NOT** execute unsolicited tool calls. File inspections, diffs, and reviews are done via direct text and explicit user request to conserve turns.
- **Permanent Solution:** In `main.py`, catch `errors.APIError` (specifically `code == 400` + "ancestor"), reset interaction chain (`previous_interaction_id = None`), reload system instructions via `load_context(active_role)`, and re-issue prompt cleanly without crashing.

## Active Next Steps
1. In a fresh session (`[N]`), finalize the in-progress review of `main.py` without tool calls:
   - Verify `save_session()`, `select_session()`, and `generate_summary()`.
   - Review the `try ... except errors.APIError` ancestor recovery loop.
2. Once review is approved by user, write the finalized `main.py` to disk.
3. Commit `main.py` to Git on `master`.
4. Implement graceful `KeyboardInterrupt` (`Ctrl+C`) handling and commit separately.
