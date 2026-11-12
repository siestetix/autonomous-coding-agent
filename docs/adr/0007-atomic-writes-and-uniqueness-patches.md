# 7. Atomic File Modifications and Uniqueness-Guarded Patching

Date: 2026-11-10

## Status

Accepted

## Context

Permitting an autonomous agent to modify source code introduces severe integrity and operational failure modes:

1. **Partial Write Corruption:** Using direct stream writes (`open(path, "w")`) risks leaving files truncated or corrupted if process termination or power loss occurs mid-write.
2. **Cross-Filesystem Rename Failures:** Creating temporary files in system `/tmp` fails atomic replacement (`os.replace`) when the workspace resides on a separate partition or volume mount.
3. **Token Inefficiency and Line Dropping:** Overwriting entire 300-line files to change minor lines exhausts output tokens and increases the probability of hallucinated omissions.
4. **Ambiguous Multi-Site Replacements:** Unconstrained search-and-replace operations risk silently patching the wrong location if the target snippet appears multiple times in the file.

## Decision

We implemented a deterministic two-tier modification protocol with atomic safety and pre-execution validation:

### 1. Atomic Full Writes (`write_file`)
* Missing parent directories are created automatically via `target.parent.mkdir(parents=True, exist_ok=True)`.
* Trailing slashes are explicitly rejected to prevent directory/file naming confusion.
* Content is written to a unique `tempfile.NamedTemporaryFile` allocated inside `target.parent` (guaranteeing the same filesystem partition).
* Atomic replacement is executed via `os.replace()`, guaranteeing an instantaneous filesystem pointer swap with zero partial-file risk.

### 2. Surgical Uniqueness Patching (`patch_file`)
* Line endings are normalized (`\r\n` -> `\n`) across content and target blocks.
* Exact string matching enforces strict uniqueness: `content.count(search_block) == 1`. Invocations matching 0 or >1 occurrences are immediately aborted with corrective directives.
* Replacement executes with `replace(..., 1)` as a defense-in-depth constraint, followed by atomic temporary file swap.

### 3. Visual Previews and Early-Abort Gate
* In-memory unified diffs (`difflib`) with ANSI terminal coloring are rendered in the Tier 2 Human-in-the-Loop gate before user approval.
* The orchestrator (`main.py`) validates preview generation: if an error or ambiguity is detected, the execution is automatically rejected back to the model without presenting a doomed prompt to the human operator.

## Consequences

### Positive
* **Zero Corruption Guarantee:** Files remain completely intact or transition atomically to the new state.
* **Token Optimization:** `patch_file` replaces targeted blocks with minimal context overhead.
* **Deterministic Replacement:** Prevents silent regressions caused by matching unintended duplicate lines.
* **Ergonomic Safety:** Human review is assisted by visual `git diff` previews; doomed patches auto-abort without operator friction.

### Negative / Trade-offs
* **Strict Whitespace Sensitivity:** `patch_file` requires exact whitespace and indentation matching. Hallucinated newlines or indentation mismatches trigger validation failures.
