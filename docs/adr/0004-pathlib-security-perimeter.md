# 4. Canonical Path Resolution and Filesystem Boundary Enforcement

Date: 2026-11-05

## Status

Accepted

## Context

Filesystem tools (`read_file`, `list_directory`, `write_file`, `patch_file`) accept arbitrary path arguments from LLMs. Naive implementations relying on string manipulation and `os.path.abspath` introduce critical security vulnerabilities:

1. **Prefix Collisions:** Checking `full_path.startswith(WORKSPACE_DIR)` is vulnerable to neighbor-directory collisions. If `WORKSPACE_DIR` is `/app/workspace`, an access to `/app/workspace-secret/keys.env` erroneously passes the check because the string prefix matches.
2. **Symlink Escapes:** `os.path.abspath` normalizes `.` and `..` textually, but does not dereference filesystem symlinks. A repository symlink pointing to `/etc/passwd` passes `abspath` checks while escaping the sandbox.
3. **Duplication Risk:** Replicating security validation across every tool creates divergence and regression risks when new tools are implemented.

## Decision

We centralized all filesystem path resolution into an internal security validator, `_resolve_path(path: str) -> Path`, located in `tools.py`.

The implementation enforces the boundary using modern `pathlib.Path` semantics:
1. **Canonicalization:** `(WORKSPACE_DIR / path).resolve()` canonicalizes symlinks to their physical targets and eliminates traversal tokens (`..`).
2. **Boundary Invariant:** `target.is_relative_to(WORKSPACE_DIR)` verifies that the canonical target resides strictly within the workspace directory tree.
3. **Explicit Failure:** Any boundary violation immediately raises a `PermissionError`, terminating the tool invocation before any filesystem I/O occurs.

## Consequences

### Positive
* **Single Source of Truth:** All filesystem tools delegate security validation exclusively to `_resolve_path()`.
* **Immunity to Traversal Vectors:** Symlink escapes, prefix collisions, and relative traversal sequences are resolved and rejected uniformly.
* **Support for Internal Absolute Paths:** Legitimate absolute paths pointing within `WORKSPACE_DIR` resolve correctly without error.

### Negative / Trade-offs
* **Strict Confinement:** The agent cannot inspect or reference files outside `WORKSPACE_DIR` under any circumstances. Symlinks must resolve strictly within the boundary.
