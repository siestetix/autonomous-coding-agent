# 8. Three-Tier Credential Resolution via Linux Secret Service

Date: 2026-11-11

## Status

Accepted

## Context

Autonomous AI agents require cloud API credentials (`GEMINI_API_KEY`) to function. Standard credential management strategies introduce severe security or operational liabilities:

1. **Plaintext Files (`.env`):** Storing API keys in plaintext on local storage risks accidental exposure via filesystem inspection or unencrypted backups.
2. **Manual Shell Exports:** Requiring operators to manually run `export GEMINI_API_KEY="..."` introduces friction on every terminal restart and permanently leaks secrets into shell history files (`~/.bash_history`).
3. **Sandbox Isolation:** Running developer tooling inside containerized environments (such as Flatpak VSCodium) isolates terminal processes from host session exports, causing credentials to be lost on restart.

## Decision

We implemented a three-tier credential resolution protocol in `config.py` executed automatically at module load time.

The resolution engine evaluates credentials in strict order of security and precedence:
1. **Explicit Environment:** Preserves existing `GEMINI_API_KEY` shell variables or CI/CD overrides without interference.
2. **Encrypted OS Keyring (Primary):** Queries the Linux FreeDesktop Secret Service via `secret-tool lookup token gemini_api`, retrieving credentials encrypted under the user's login password. If executed inside a containerized runtime where `secret-tool` is uninstalled locally, the command dynamically bridges to the host via `flatpak-spawn --host`.
3. **Local File Fallback:** If the keyring is unavailable (e.g. headless servers or non-Linux systems), parses a local `.env` file if present.

## Consequences

### Positive
* **Zero Plaintext Secrets on Disk:** Eliminates the necessity of storing unencrypted API keys in project repositories.
* **Frictionless Developer Ergonomics:** Terminal restarts and editor closures no longer require manual re-export commands.
* **Container Transparency:** `flatpak-spawn` integration bridges the container sandbox to host desktop keyrings seamlessly.
* **Portable Degradation:** Gracefully falls back to `.env` or shell variables on non-Linux platforms.

### Negative / Trade-offs
* **Desktop Daemon Dependency:** Primary keyring retrieval requires an active D-Bus Secret Service daemon (GNOME Keyring, KWallet, or KeePassXC). Headless servers rely on Tier 3.
