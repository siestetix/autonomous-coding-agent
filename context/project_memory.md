# Shared Project Memory: Autonomous Coding Agent Platform

### 1. Project Mission & Identity
Building a secure, autonomous, terminal-native AI coding agent capable of safe filesystem modifications, isolated code execution, and persistent project continuity.

### 2. Architectural Invariants (Non-Negotiables)
- **Execution Sandbox:** Project code runs exclusively in an air-gapped Podman + gVisor (`runsc`) container (`--read-only`, `--network none`, 64MB tmpfs).
- **Filesystem Boundary:** All file tools must validate containment via `_resolve_path()` (`Path.is_relative_to(WORKSPACE_DIR)`).
- **Modification Protocol:** Full writes use atomic temporary swaps (`os.replace`). Patches require strict single-occurrence exact matching (`count == 1`).
- **Human-in-the-Loop:** Read tools are auto-approved (Tier 1). File writes, patches, and code execution require visual diff confirmation with single-turn steering (Tier 2).
- **Credential Storage:** API credentials resolve dynamically via OS Keyring (`secret-tool`) or environment. Never store plaintext `.env` on disk.

### 3. Core Subsystems & Workspace State
- **Modules (DAG Architecture):** `main.py` (coordinator), `tools.py` (tool registry), `config.py` (paths/credentials), `logger.py` (audit), `session.py` (lifecycle/persistence), `context.py` (prompts), `cli.py` (input/previews), `diff_utils.py` (diff engine).
- **Session Persistence:** `sessions.json` stores conversation pointers, creation timestamps, role tags, and 140-char summaries.
- **Self-Healing Recovery:** `main.py` catches Google's ~25-turn HTTP 400 ancestor depth wall and 404 timeouts, seamlessly re-bootstrapping fresh root turns without session data loss.
- **Quality Gate:** 66 unit tests passing across 7 mirror modules in `tests/`, enforced by tracked `.githooks/pre-commit`.
- **Governance:** Architecture Decision Records versioned in `docs/adr/`.

### 4. Active Objective & Sprint
- **Current Sprint:** Automated Live Compaction & Shared Project Memory (`feat/context-compaction`).
- **Immediate Goal:** Establishing the Shared Project Memory blackboard to eliminate context bloat, slash API billing, and enable multi-agent collaboration.

### 5. Environment Quirks & Operational Gotchas
- **Host Podman Bridging:** VSCodium runs in Flatpak, so container execution bridges to host Podman via `flatpak-spawn --host`. (Linux `secret-tool` works natively).
- **Trailing Newlines in Diffs:** Files lacking trailing newlines require line-ending normalization in `diff_utils` to avoid merged diff lines.
- **The 10-Line Patch Rule:** Keep `search_block` small and surgical (~5–10 lines) anchored on unique local tokens; decompose multi-section edits into sequential patches.
- **Strict Patch-First Policy:** Always patch existing files; `write_file` is reserved strictly for creating new files.
- **Strict Schema Grounding:** Adhere strictly to declared tool definitions in `tools.py`; never hallucinate parameters from external conventions.
