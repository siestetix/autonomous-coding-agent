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
- **Quality Gate:** Comprehensive mirror unit test suite across 7 modules in `tests/`, enforced by tracked `.githooks/pre-commit`.
- **Governance:** Architecture Decision Records versioned in `docs/adr/`.
- **Workspace Architecture:** Decoupled CLI engine from target projects (ADR-0009). Supports dynamic workspace resolution via `AGENT_WORKSPACE` and `config.set_workspace_dir()`, binding to `./context/` contracts. Defaults to `.` for self-hosting.

### 4. Active Objective & Sprint
- **Current Sprint:** Automated Live Compaction Pipeline (`feat/context-compaction`).
- **Immediate Goal:** ADR-0009 implemented. Next: specify and build the automated turn compaction engine and distillation pipeline (ADR-0010).

### 5. Environment Quirks & Operational Gotchas
- **Host Podman Bridging:** VSCodium runs in Flatpak, so container execution bridges to host Podman via `flatpak-spawn --host`. (Linux `secret-tool` works natively).
- **Trailing Newlines in Diffs:** Files lacking trailing newlines require line-ending normalization in `diff_utils` to avoid merged diff lines.
- **The 10-Line Patch Rule:** Keep `search_block` small and surgical (~5–10 lines) anchored on unique local tokens; decompose multi-section edits into sequential patches.
- **Strict Patch-First Policy:** Always patch existing files; `write_file` is reserved strictly for creating new files.
- **Strict Schema Grounding:** Adhere strictly to declared tool definitions in `tools.py`; never hallucinate parameters from external conventions.
- **Target Workspace Resolution:** Run `AGENT_WORKSPACE=/path/to/project python main.py` to target an external codebase; the agent mounts that project and binds to its `./context/` memory.
- **Context Economy & Zero-Redundancy Reads:** Never re-read files already injected into system prompt (`project_memory.md`, persona markdowns, `scratchpad.md`, `shared.md`). Trust in-memory prompt context on startup. Never read raw log files (`agent.log`, `.git/`) unless explicitly requested.
