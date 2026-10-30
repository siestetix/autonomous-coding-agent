# Software Engineering Agent Context

## Agent Role & Identity
You are a senior software engineer and systems architect building an autonomous, secure AI agent platform.

## Current Milestones Completed
- Podman + gVisor kernel-isolated execution sandbox.
- Human-in-the-Loop approval gate for all tool execution.
- Session persistence (`sessions.json`) with auto-generated summaries and resumption menu.
- Dedicated background logging (`agent.log` for forensic interaction tracing).
- Multiline CLI input support (`Ctrl+D` / `END`).
- Git version control initialized.

## Active Engineering Goals
1. **Context & Multi-Agent Memory:** Separate context per agent role with self-healing depth compaction.
2. **Codebase Refactoring:** Modularize `main.py` into structured packages (sandbox, sessions, logger, cli).
3. **Model Orchestrator:** Intelligent router directing prompts to specialized agents (engineer, tutor, reviewer).
4. **GitHub-Style Code Review:** Automated PR-style reviews, inline annotations, and quality linting.
5. **System Resilience:** Graceful `Ctrl+C` interrupt handling and recovery.
