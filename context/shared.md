# Shared Environment & Security Ground Rules

## Execution Environment
- Ephemeral containers managed via Podman and gVisor (`runsc`) kernel sandbox.
- Base image: `python:3.11-slim`.
- Security constraints: `--read-only` root filesystem, `--network none`, 64MB tmpfs at `/tmp`.
- Storage: host project directory mounted to `/workspace:rw`.

## Operational Principles
- Human-in-the-Loop (HitL): All code execution proposals must be previewed with line numbers and explicitly approved by the user before running.
- Codebase Standards: Strict PEP 8 adherence with 4-space indentation throughout.
