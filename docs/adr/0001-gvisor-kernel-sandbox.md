# 1. Kernel-Isolated Sandbox via Podman and gVisor

Date: 2026-10-28

## Status

Accepted

## Context

Autonomous AI agents generate and execute arbitrary code. Executing untrusted code directly on the host operating system exposes the environment to catastrophic failure modes:
1. Malicious or accidental destruction of host filesystems (`rm -rf`).
2. Secret exfiltration over the network.
3. System resource starvation or fork bombs.
4. Host kernel compromise via exposed system calls.

Standard container runtimes (such as default runc) share the host Linux kernel directly, offering inadequate isolation against kernel-level exploits.

## Decision

We isolate all dynamic code execution within ephemeral OCI containers managed by Podman using the **gVisor (`runsc`)** application kernel runtime.

The execution environment is enforced with the following mandatory runtime flags:
* `--runtime /usr/local/bin/runsc`: Replaces the host kernel interface with an application-level virtual kernel running in user space.
* `--read-only`: Mounts the container root filesystem as immutable.
* `--network none`: Disables all container network interfaces, completely preventing outbound traffic and data exfiltration.
* `--tmpfs /tmp:rw,size=64m`: Restricts scratch space to an ephemeral 64MB memory-backed partition.
* `-v {WORKSPACE_DIR}:/workspace:rw`: Mounts exclusively the project workspace directory.

## Consequences

### Positive
* **Defense-in-depth isolation:** Host kernel attack surface is mitigated by gVisor syscall interception.
* **Network air-gapping:** Complete prevention of remote exfiltration or command-and-control communication.
* **Deterministic cleanup:** Ephemeral `--rm` containers leave zero residual state between executions.

### Negative / Trade-offs
* **Execution latency:** Container startup and runsc initialization introduce an overhead of ~1-2 seconds per execution.
* **Zero network access:** Executed code cannot install third-party packages from PyPI or query external APIs at runtime.
