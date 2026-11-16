# 9. Hierarchical Memory and Shared Blackboard Architecture

Date: 2026-11-11

## Status

Accepted

## Context

Conversational AI coding agents interact with external language model APIs using turn-based message histories. In a naive implementation, all project background, architectural rules, recent actions, and tool execution outputs accumulate into a single linear conversation transcript.

This monolithic transcript approach suffers from critical architectural failures:
1. **Context Window Exhaustion & Ancestor Depth Limits:** Long interaction chains trigger provider-side limits (e.g., Google GenAI ~25-turn HTTP 400 ancestor depth walls) or degrade model reasoning quality through attention saturation.
2. **Exponential Token Billing:** Resending uncompacted historical tool outputs on every turn incurs quadratic token costs without providing actionable signal.
3. **Multi-Agent Siloing:** Coupling memory to an individual session or agent persona (e.g., an "Engineer" thread) prevents subsequent roles (e.g., "Code Reviewer" or "Product Manager") from accessing previous work without manual re-prompting.
4. **Catastrophic Amnesia on Reset:** Flushing conversation history to escape turn limits discards hard-won operational discoveries (e.g., runtime quirks, architectural invariants, and active backlog state).
5. **Tool and Vendor Lock-in:** Storing project knowledge in proprietary agent session stores or internal agent databases prevents operators from switching between tools (e.g., transitioning between this autonomous agent, Claude Code, Cursor, or Aider).
6. **Coupling of Tool vs. Project:** Embedding target projects inside the agent platform codebase creates git history tangles, asymmetric sandboxing boundaries, and repository sprawl.

## Decision

We establish a **Hierarchical Memory Architecture** grounded in an **Agent-Agnostic, Portable Project Blackboard**. 

We decouple the **Agent Platform (the tool)** from the **Target Project (the workspace)**. Every project—including the agent codebase itself when self-hosting—is an independent Git repository that owns its own cognitive memory stored in standard Markdown files under `./context/`. Memory is decoupled from ephemeral cloud interaction chains and partitioned into four distinct tiers based on lifespan, churn rate, and access pattern:

### 1. The Memory Hierarchy

```text
┌────────────────────────────────────────────────────────────────────────┐
│ 1. LONG-TERM MEMORY: The Shared Blackboard                             │
│    - Location: context/project_memory.md                               │
│    - Lifespan: Permanent across all sessions and personas.             │
│    - Structure: Mission, Invariants, Subsystems, Sprint, Quirks.       │
│    - Cost: ~400–600 tokens (Loaded into active prompt at startup).     │
├────────────────────────────────────────────────────────────────────────┤
│ 2. SHORT-TERM MEMORY: The Working Scratchpad                           │
│    - Location: context/scratchpad.md (or active working state)         │
│    - Lifespan: Transient. High churn. Scoped to the active feature.    │
│    - Structure: Immediate sub-tasks, uncommitted diff hypotheses.      │
│    - Cost: ~200–300 tokens (Loaded into active prompt).                │
├────────────────────────────────────────────────────────────────────────┤
│ 3. EPISODIC MEMORY: The Chronological Session Journal                  │
│    - Location: context/journal/YYYY-MM-DD_<seq>_<slug>.md              │
│    - Lifespan: Permanent append-only audit trail on disk.              │
│    - Structure: Timestamps, tool invocations, user decisions.         │
│    - Cost: 0 tokens (Queried on-demand via read_file; never preloaded) │
├────────────────────────────────────────────────────────────────────────┤
│ 4. STRUCTURAL PERCEPTION: Dynamic Codebase Map                         │
│    - Location: Ephemeral AST outline generated on the fly.             │
│    - Lifespan: Zero disk retention; computed dynamically.              │
│    - Cost: ~300–500 tokens when structural indexing is required.       │
└────────────────────────────────────────────────────────────────────────┘
```

### 2. The Blackboard Pattern for Multi-Agent Collaboration
Project knowledge is bound to the **Repository / Project**, not to an individual agent persona or session row. 
* Personas (`context/engineer.md`, `context/python_tutor.md`) define static behavioral constraints, execution permissions, and role guidelines.
* The Blackboard (`context/project_memory.md`) maintains dynamic project ground truth. Multiple specialized agents (e.g., Planner, Coder, Reviewer) read from and write to the same shared blackboard, enabling seamless collaboration without inter-agent context replication.

### 3. Separation of Responsibilities and Storage Boundary
* **The Agent Platform (The CLI Engine):**
  - Manages execution sandboxing (gVisor/Podman), tool dispatch, API interactions, and diff confirmation gates.
  - Maintains reusable agent personas (`context/personas/<role>.md`) defining role-specific behavioral policies and rules.
  - Accepts a target workspace boundary (`WORKSPACE_DIR`).
* **The Target Project (The Repository):**
  - Owns domain source code, tests, and documentation.
  - Owns its cognitive memory via the standardized `./context/` contract (`project_memory.md`, `scratchpad.md`, `journal/`).
  - Maintains an isolated runtime environment (`.venv/`), guaranteeing project dependencies never leak into the host agent or sibling projects.
* **Dogfooding Symmetry:**
  - When the agent platform is used to develop itself, `WORKSPACE_DIR` is set to `.` (the agent repo root).
  - External projects live as independent sibling repositories on disk, ensuring clean git histories and isolated sandboxes.

### 4. Zero Vendor Lock-in & Tool Portability
Because all memory tiers are stored in standard Markdown files directly inside the project repository:
* **Multi-Agent Interoperability:** Specialized personas (e.g., Product Manager, Software Engineer, Code Reviewer) read and write to the same `project_memory.md` blackboard without inter-agent context synchronization buses.
* **External Agent Portability:** If an operator opens the repository in Claude Code, Cursor, or Aider, the external tool can consume and update `context/project_memory.md` and `context/scratchpad.md` natively with zero proprietary dependencies.

## Consequences

### Positive
* **Bounded Active Context:** The active prompt baseline (Persona + Blackboard + Scratchpad) remains bounded under 1,500 tokens regardless of project lifespan, slashing token costs and eliminating attention drift.
* **Complete Agent Portability:** Zero proprietary databases or binary formats; standard Markdown files guarantee zero vendor lock-in.
* **Git Isolation:** Each project maintains its own isolated commit history, branches, and episodic journals without monorepo pollution.
* **Resilience to Provider Resets:** Conversation chains can be safely recycled or re-bootstrapped when hitting provider depth limits without losing architectural ground truth.
* **Role Interoperability:** Any persona loaded into the workspace inherits complete operational awareness instantly.
* **Clean Sandboxing & Dependency Hygiene:** `_resolve_path()` boundary enforcement maps 1-to-1 to the project root, and dedicated project `.venv/` prevents cross-project dependency conflicts.

### Negative / Trade-offs
* **Sync Discipline:** Agents and compaction routines must explicitly maintain the blackboard and scratchpad state on disk; uncommitted memory will not survive session drops.
* **Compaction Complexity:** Requires a dedicated automated compaction pipeline (to be formalized in ADR-0010) to periodically distill interaction turns into blackboard and journal entries.
