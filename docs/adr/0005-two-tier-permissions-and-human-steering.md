# 5. Two-Tier Tool Permission Model and Single-Turn Human Steering

Date: 2026-11-05

## Status

Accepted

## Context

Autonomous agents operate by calling tools to inspect environments, execute code, and modify files. These tools have starkly divergent risk profiles:
* Reading files or listing directories are idempotent, read-only operations.
* Running shell code, writing files, or applying patches modify persistent state and execute untrusted logic.

Two extreme approaches fail in practice:
1. **Unrestricted Autonomy:** Allowing all tools to run without review risks unintended file corruption, resource leaks, or prompt-injection attacks.
2. **Total Prompting (Over-Gating):** Prompting for human approval on every trivial read operation induces operator approval fatigue, leading users to blindly approve dangerous actions without reviewing them.
3. **Turn Inefficiency on Rejection:** Traditional rejection prompts create multi-turn latency: when a human declines an action, the LLM must ask *"What should I do instead?"*, requiring an extra turn for corrective instructions.

## Decision

We implemented a two-tier permission policy combined with single-turn corrective steering:

### 1. Two-Tier Policy Classification
Every registered `Tool` specifies a mandatory security flag, `requires_approval: bool`:
* **Tier 1 (Auto-Approved):** Read-only inspection tools (`read_file`, `list_directory`). These execute immediately without user interruption.
* **Tier 2 (Human-in-the-Loop Gate):** State-modifying or code-execution tools (`execute_python_code`, `write_file`, `patch_file`). Execution halts to present an explicit confirmation prompt.

### 2. Single-Turn Human Steering
The Tier 2 approval prompt accepts three distinct input modalities:
1. **Approval (`y` / `yes`):** Invokes the tool handler immediately.
2. **Standard Rejection (`n` / `no` / Enter):** Returns a rejection directive instructing the model to propose an alternative.
3. **Corrective Feedback (Arbitrary text):** If the operator types corrective instructions (e.g., *"Don't use regex, use splitlines"*), the input is injected directly into the tool result payload:
   `"Execution rejected by user with instructions: '{feedback}'"`

This instructs the model to self-correct its parameters and re-attempt the tool call within the exact same conversation turn.

## Consequences

### Positive
* **Mitigated Approval Fatigue:** Developers review only destructive actions while harmless reads execute seamlessly.
* **Rapid Self-Healing:** Operators steer flawed agent plans in a single interaction without conversational round-trip overhead.
* **Extensible Policy:** New tools declare their tier declaratively at registration in `TOOL_REGISTRY`.

### Negative / Trade-offs
* **Classification Discipline:** Developers must rigorously ensure that state-modifying or network-enabled tools are never marked as Tier 1.
