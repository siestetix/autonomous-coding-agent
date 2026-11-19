# Active Working Scratchpad

## Current Sprint: Token Guardrails & Context Conservation
- **Status:** Phase 1 Complete (Dynamic HitL approval for context files, logs, and journals implemented and verified).
- **Context:** Previous session hit 112k tokens due to unconstrained `read_file` chaining on context files and raw logs.

### Priority 1: Hard Token Guardrails (`tools.py`)
- [x] Require Tier 2 human approval for reading system context markdowns (`context/*.md`), logs (`*.log`), historical journals (`context/journal/`), and `.git/`.
- [ ] Enforce a maximum read slice limit of 100 lines per call on `read_file`.
- [ ] Implement the INTENT feature (mandatory intent parameter / loop circuit breaker).

### Priority 2: Session Exit Bug Investigation (`session.py`)
- Reproduce empty `id: ""` and duplicate prepended session record on shutdown (Backlog Item #12).

### Invariant Rules
- Keep reads surgical (<100 lines).
- Never read raw logs or historical journals unless explicitly approved.
- Trust in-memory prompt context on startup; avoid speculative reads of prompt markdowns, reserving reads for surgical patch preparation under Tier 2 approval.
