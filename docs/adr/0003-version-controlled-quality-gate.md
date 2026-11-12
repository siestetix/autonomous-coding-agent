# 3. Version-Controlled Quality Gate via Custom Git Hooks

Date: 2026-11-04

## Status

Accepted

## Context

As the codebase incorporated multiple interdependent subsystems (session persistence, API exception shielding, and signal handling), manual test execution became an unreliable quality assurance gate. Relying on operator memory to invoke test runners prior to committing risks regressions entering `master`.

Furthermore:
1. Standard Git hooks (`.git/hooks/`) are unversioned and local to an individual clone, preventing uniform enforcement across different checkouts and developer setups.
2. Development setups frequently involve heterogeneous execution environments (multiple Python versions, project-specific virtual environments, and containerized runtimes). Static hook scripts with hardcoded interpreter paths fail when executed across different environments.

## Decision

We established an automated pre-commit quality gate version-controlled directly within the repository.

1. **Tracked Hooks Directory:** Custom hooks are maintained in a tracked `.githooks/` directory in the repository root and activated via Git configuration:
   ```bash
   git config core.hooksPath .githooks
   ```
2. **Dynamic Interpreter Discovery:** The `.githooks/pre-commit` script dynamically resolves the appropriate Python binary by evaluating environments in order of priority:
   * Active virtual environment (`$VIRTUAL_ENV`)
   * Project-local virtual environments (standard `.venv/` or custom virtual environment paths)
   * System interpreter (`command -v python3`)
3. **Automated Discovery Execution:** The resolved interpreter executes `$PYTHON_BIN -m unittest discover -s tests -v` across the entire test suite before Git accepts the commit.
4. **Hard Rejection Gate:** If any test fails (exit code $\neq 0$), the commit is aborted immediately.

## Consequences

### Positive
* **Zero-Regression Invariant:** A commit physically cannot be created unless 100% of the test suite passes.
* **Version-Controlled Enforcement:** Pre-commit rules and checks are tracked in Git history and shared across all clones.
* **Environment Portability:** Dynamically adapts to whichever virtual environment, system Python, or container runtime is active.

### Negative / Trade-offs
* **Commit Latency:** Introduces a ~1-2 second execution delay to every `git commit`.
* **Explicit Bypass Required:** Emergency bypasses require explicit `git commit --no-verify`.
