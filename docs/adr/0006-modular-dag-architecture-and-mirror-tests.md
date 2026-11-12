# 6. Modular Architecture and 1-to-1 Mirror Test Package

Date: 2026-11-06

## Status

Accepted

## Context

Early development consolidated all agent responsibilities into a single monolithic script (`main.py`). This combined:
* Filesystem path definitions and environment configuration.
* Interaction audit logging.
* Session persistence and interactive CLI menus.
* System context markdown assembly.
* Terminal input handling and interrupt shields.
* The core interaction loop, tool dispatch, and self-healing recovery.

This high coupling complicated unit testing, required complex multi-target mock patching, and increased the risk of circular dependencies as new tools were introduced.

## Decision

We decomposed the monolith into single-responsibility modules structured as a strict unidirectional Directed Acyclic Graph (DAG):
* **Configuration:** `config.py` acts as the foundational root with zero internal project dependencies.
* **Core Services:** `logger.py`, `context.py`, and `tools.py` import downward from `config.py`.
* **Presentation & Diffs:** `diff_utils.py` imports path validation from `tools.py`; `cli.py` imports diff formatting from `diff_utils.py`.
* **Session Management:** `session.py` manages persistence using `config.py` and `logger.py`.
* **Coordinator:** `main.py` serves exclusively as the top-level orchestrator, consuming component modules without any component depending back on `main.py`.

Additionally, test files were extracted into a dedicated `tests/` package that mirrors the source architecture 1-to-1:
```text
cli.py          <-> tests/test_cli.py
config.py       <-> tests/test_config.py
context.py      <-> tests/test_context.py
diff_utils.py   <-> tests/test_diff_utils.py
logger.py       <-> tests/test_logger.py
main.py         <-> tests/test_main.py
session.py      <-> tests/test_session.py
tools.py        <-> tests/test_tools.py
```

## Consequences

### Positive
* **Strict Unidirectional Flow:** Eliminates circular import risks via explicit dependency layering.
* **Isolated Unit Testing:** Each module can be tested in isolation with localized mocks.
* **Automated Discovery:** Conforms to standard `python3 -m unittest discover -s tests`.

### Negative / Trade-offs
* **Mock Alignment:** Tests must patch attributes in the module where they are looked up, requiring discipline when moving functions between modules.
