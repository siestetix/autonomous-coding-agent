# Shared Project Memory: Autonomous Coding Agent Platform

### 1. Project Mission & Identity
Building a local, secure, stateful, and autonomous multi-persona AI coding agent where specialized roles work in tandem to design, build, and evolve software projects—including safely self-hosting and improving its own underlying platform—across persistent multi-session workflows.

### 2. Architectural Invariants (Non-Negotiables)
- **Execution Sandbox:** Project code runs exclusively in an air-gapped Podman + gVisor (`runsc`) container (`--read-only`, `--network none`, 64MB tmpfs).
- **Filesystem Boundary:** All file tools must validate containment via `_resolve_path()` (`Path.is_relative_to(WORKSPACE_DIR)`).
- **Modification Protocol:** Full writes use atomic temporary swaps (`os.replace`). Patches require strict single-occurrence exact matching (`count == 1`).
- **Human-in-the-Loop:** Routine inspection tools are auto-approved (Tier 1). State-modifying tools, code execution, and sensitive reads (system context files, raw logs, historical journals, and `.git/`) dynamically require human confirmation (Tier 2).
- **Credential Storage:** API credentials resolve dynamically via OS Keyring (`secret-tool`) or environment. Never store plaintext `.env` on disk.
- **Context Economy & Guardrails:** Injected system instructions, memory, and personas must not be speculatively re-read to avoid context bloat; surgical reads are reserved for targeted patch preparation under Tier 2 approval. `read_file` enforces a 100-line slice limit. `CircuitBreaker` enforces a budget of 2 free reads per turn, dynamically elevating subsequent reads to Tier 2 approval to prevent speculative sprawl, while identical consecutive calls are halted autonomously. Tools declare a mandatory `intent` parameter.

### 3. Core Subsystems & Workspace State
- **Modules (DAG Architecture):** `main.py` (coordinator), `tools.py` (tool registry & dynamic two-tier policy), `config.py` (paths/credentials/`ModelRegistry`), `logger.py` (audit), `session.py` (lifecycle/persistence), `context.py` (prompts), `cli.py` (input/previews), `diff_utils.py` (diff engine).
- **Model Tiers:** `ModelRegistry` in `config.py` centralizes vendor-agnostic frozen tiers (`BASIC`, `MEDIUM`, `ADVANCED`, `LIGHTWEIGHT`) with environment variable overrides, defaulting to the Gemini 4 family.
- **Session Persistence:** `sessions.json` stores conversation pointers, creation timestamps, role tags, and 140-char summaries.
- **Self-Healing Recovery:** `main.py` catches Google's ~25-turn HTTP 400 ancestor depth wall and 404 timeouts, seamlessly re-bootstrapping fresh root turns without session data loss.
- **Quality Gate:** Comprehensive mirror unit test suite across 8 modules in `tests/`, enforced by tracked `.githooks/pre-commit`.
- **Governance:** Architecture Decision Records versioned in `docs/adr/`.
- **Workspace Architecture:** Decoupled CLI engine from target projects (ADR-0009). Supports dynamic workspace resolution via `AGENT_WORKSPACE` and `config.set_workspace_dir()`, binding to `./context/` contracts. Defaults to `.` for self-hosting.

### 4. Active Objective & Sprint
- **Sprint:** Gemini 4 Migration, Model Tiers & Test Coverage (Completed)
- **Branch:** `test/gemini4-migration`
- **Deliverables:**
  - Unit test coverage for `ModelRegistry`, `generate_summary`, and `main.py` model/null-safety behavior.
  - Runtime SDK import decoupling (`TYPE_CHECKING`) in `session.py` for minimal-container test compatibility.
  - Roadmap and milestone updates in `docs/`.
*(Technical implementation details, checklists, and live handoff state reside in `context/scratchpad.md`)*

### 5. Environment Quirks & Operational Gotchas
- **Host Podman Bridging:** VSCodium runs in Flatpak, so container execution bridges to host Podman via `flatpak-spawn --host`. (Linux `secret-tool` works natively).
- **Trailing Newlines in Diffs:** Files lacking trailing newlines require line-ending normalization in `diff_utils` to avoid merged diff lines.
- **The 10-Line Patch Rule:** Keep `search_block` small and surgical (~5–10 lines) anchored on unique local identifiers or surrounding code lines; decompose multi-section edits into sequential patches.
- **Strict Patch-First Policy:** Always patch existing files; `write_file` is reserved strictly for creating new files.
- **Strict Schema Grounding:** Adhere strictly to declared tool definitions in `tools.py`; never hallucinate parameters from external conventions.
- **Target Workspace Resolution:** Run `AGENT_WORKSPACE=/path/to/project python main.py` to target an external codebase; the agent mounts that project and binds to its `./context/` memory.
- **Context Economy & Sensitive Reads:** Trust in-memory prompt context on startup; avoid speculative reads of prompt markdowns or raw logs. Reading system context files, logs, or git internals requires Tier 2 human approval, with reads kept surgical for patch preparation.
- **Sandbox vs. Host Dependencies:** `execute_python_code` runs inside an ephemeral `python:3.11-slim` container without `google-genai`. Keep type-only SDK imports behind `if TYPE_CHECKING:` (with `from __future__ import annotations`) and isolate missing external SDKs inside unit test harnesses.
