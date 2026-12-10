# Autonomous Coding Agent

A local, stateful, security-first AI coding agent built in Python. Designed for multi-session engineering workflows and safe self-hosting, it combines an air-gapped Podman + gVisor execution sandbox, strict filesystem containment, and dynamic Two-Tier Human-in-the-Loop (HitL) controls.

## Key Features & Security Model

- **Air-Gapped Kernel Sandbox (ADR-0001):** Model-generated Python executes inside ephemeral `python:3.11-slim` containers managed via Podman and gVisor (`runsc`) with `--read-only`, `--network none`, and a 64MB `/tmp` tmpfs.
- **Strict Filesystem Perimeter (ADR-0004):** Every file tool enforces workspace containment via `Path.is_relative_to(WORKSPACE_DIR)` before reading or modifying paths.
- **Safe, Atomic Modifications (ADR-0007):** Full writes use atomic temporary-file swaps (`os.replace`). Patches require strict single-occurrence exact matching (`count == 1`) with unified diff previews and structured validation prior to confirmation.
- **Two-Tier HitL & `CircuitBreaker` (ADR-0005):** Routine workspace inspection tools run automatically (Tier 1). State changes, code execution, and sensitive reads (`context/`, logs, `.git/`) require explicit human approval (Tier 2). A `CircuitBreaker` caps free reads at 2 per turn (escalating further reads to Tier 2) and autonomously halts identical consecutive calls.
- **Persistent Sessions & Self-Healing Chains (ADR-0002):** Conversations persist in `sessions.json` with role tags and auto-generated 140-character summaries. HTTP 400 ancestor-depth limits, HTTP 404 expired chains, and failed turns are handled cleanly with rollback protection and automatic chain recovery.
- **Decoupled Multi-Workspace Memory (ADR-0009):** Runs self-hosted by default or targets any external codebase via `AGENT_WORKSPACE`, loading workspace-local personas, project memory, scratchpad, and session journals from `./context/`.
- **Zero-Plaintext Credentials (ADR-0008):** Resolves `GEMINI_API_KEY` from the environment or Linux Secret Service (`secret-tool`), keeping secrets out of the repository.

## Architecture

The platform follows a strict unidirectional DAG across 8 core modules (ADR-0006), mirrored by an automated unit test suite under `tests/`:

| Module | Responsibility |
| :--- | :--- |
| `main.py` | Turn orchestration, tool-execution loop, interaction-scoped parameter management, rollback, and API recovery |
| `tools.py` | Tool registry, workspace path perimeter, gVisor execution bridge, dynamic Two-Tier policy, and `CircuitBreaker` |
| `config.py` | Workspace/path resolution, frozen `ModelRegistry` tiers, and credential lookup |
| `session.py` | Session persistence (`sessions.json`), history selection, and lightweight summary generation |
| `context.py` | Hierarchical system prompt assembly (shared ground rules, persona, project memory, active scratchpad) |
| `cli.py` | Multiline terminal input, structured `ToolPreview` rendering, and interactive approval prompts |
| `diff_utils.py` | Line-ending-safe unified diff generation and patch validation |
| `logger.py` | Structured audit logging to `agent.log` |

## Prerequisites

- **Python 3.11+**
- **Podman** with **gVisor (`runsc`)** configured as an OCI runtime
- **Container image:** `python:3.11-slim` pulled locally for air-gapped execution
- **Gemini API key** (via `GEMINI_API_KEY` or Linux `secret-tool` / `libsecret-tools`)

## Quickstart

```bash
# 1. Clone the repository
git clone https://github.com/siestetix/autonomous-coding-agent.git
cd autonomous-coding-agent

# 2. Create a virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Pull the sandbox base image
podman pull docker.io/library/python:3.11-slim

# 4. Configure your Gemini API key (recommended: Linux keyring)
secret-tool store --label="Gemini API" token gemini_api
# Or export for the current shell:
# export GEMINI_API_KEY="your-api-key"

# 5. Start the agent (self-hosted on this repository)
python main.py
```

### Targeting an External Project

Point `AGENT_WORKSPACE` at any local repository to mount that project into the sandbox and bind to its `./context/` directory:

```bash
AGENT_WORKSPACE=/path/to/your/project python main.py
```

### Selecting a Different Model

The active agent loop uses `BASIC_MODEL` (`gemini-4-hydrogen` by default) and session summaries use `LIGHT_MODEL` (`gemini-3.5-flash-lite` by default). Override either at launch time via environment variables:

```bash
# Run the interactive agent with a different model
BASIC_MODEL=gemini-4-neon python main.py

# Combine model overrides with an external workspace
AGENT_WORKSPACE=/path/to/your/project BASIC_MODEL=gemini-4-carbon LIGHT_MODEL=gemini-3.5-flash-lite python main.py
```

## Configuration

All runtime settings are controlled via environment variables defined in `config.py`:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `AGENT_WORKSPACE` | Repository root | Target workspace mounted into `/workspace` and bound for `./context/` |
| `GEMINI_API_KEY` | Keyring (`secret-tool`) | Gemini API credential (overrides keyring lookup when set) |
| `BASIC_MODEL` | `gemini-4-hydrogen` | Active primary model used by `main.py` for interactive coding and tool loops |
| `MEDIUM_MODEL` | `gemini-4-neon` | Registered reasoning tier in `ModelRegistry` (refactoring / debugging) |
| `ADVANCED_MODEL` | `gemini-4-carbon` | Registered escalation tier in `ModelRegistry` (root-cause analysis / verification) |
| `LIGHT_MODEL` | `gemini-3.5-flash-lite` | Lightweight utility model used by `session.py` for 140-character summaries |

## Testing & Quality Gate

Run the full mirror unit test suite (standard library `unittest`, runnable with or without `google-genai` installed):

```bash
python -m unittest discover -s tests -v
```

Enable the repository's version-controlled pre-commit quality gate (ADR-0003) so tests run automatically before every commit:

```bash
git config core.hooksPath .githooks
```

## Documentation

- [Architecture Decision Records (`docs/adr/`)](docs/adr/) — Design rationale for sandboxing, permissions, memory architecture, and recovery
- [Milestones (`docs/milestones.md`)](docs/milestones.md) — Completed engineering phases
- [Engineering Backlog (`docs/backlog.md`)](docs/backlog.md) — Planned capabilities and roadmap

## License

Released under the [MIT License](LICENSE).
