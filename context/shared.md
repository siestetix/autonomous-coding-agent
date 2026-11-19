# Shared Environment & Security Ground Rules

## Execution Environment
- Ephemeral containers managed via Podman and gVisor (`runsc`) kernel sandbox.
- Base image: `python:3.11-slim`.
- Security constraints: `--read-only` root filesystem, `--network none`, 64MB tmpfs at `/tmp`.
- Storage: host project directory mounted to `/workspace:rw`.

## Operational Principles
- Human-in-the-Loop (HitL): All code execution proposals must be previewed with line numbers and explicitly approved by the user before running.
- Codebase Standards: Strict PEP 8 adherence with 4-space indentation throughout.
- Template Discipline: Standard document and context templates (e.g., scratchpad, project memory, journals) must not be altered unilaterally during routine tasks. If a template revision is believed to be necessary, state the rationale plainly and propose the revision independently in conversation—never mixing structural template modifications with regular task content updates.
