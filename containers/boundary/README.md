# Phase 1A — Dedicated Docker boundary

See the [quickstart](../../docs/README.md#quickstart) for the disposable lifecycle. A successful check can leave the privileged daemon running until explicit teardown.

This page covers the base manifest alone. See [Phase 1B storage](STORAGE.md) for persistent state and explicit host binds and [Phase 1C networking](NETWORK.md) for optional filtered egress, the viewer and the host gateway exception.

**Status — disconnected boundary verified with a minimal controller fixture.** This is a disconnected rehearsal for the [controller and daemon design](../../HARDENING-PLAN.md#1a-controller-and-daemon). With no arguments the controller runs a read-only identity check. The [local commands](../../docs/README.md#local-controller-commands) also support help, version, report viewing after preflight and public certificate review. It starts no scan, creates no nested container and requests no model credentials. There are no project, home or workstation socket mounts. Source sharing, persistent session data and connected egress belong to later passes.

## What this arrangement protects

The controller should stop if its dedicated daemon is absent or points at a different project. The ordinary Docker endpoint selection remains available for existing installations outside this profile. Choosing a Docker context on the workstation does not configure the nested daemon.

| Resource | Daemon | Controller |
| --- | --- | --- |
| Privileges | Privileged DinD inside OrbStack | Non-root UID/GID 65532, all capabilities dropped, no new privileges |
| Docker API | Listens only on the shared Unix socket | Read-only mount of the socket directory, supplementary group 2375 |
| Storage | Project-scoped Docker data and socket volumes | Read-only root, temporary home and CLI configuration, no direct data-volume mount |
| Network | No outer network attachment or published port | Shares the daemon's network namespace and its loopback |

**The controller still has authority over the nested daemon.** A read-only socket directory prevents ordinary file changes through the mount. It does not restrict Docker API operations. Anyone controlling that API can manage nested workloads and request access to daemon-visible resources. Privileged DinD also has broad authority inside the shared OrbStack Linux environment. Treat both services as one trust domain. A matching label detects configuration errors and cannot authenticate a malicious daemon.

Shared loopback is deliberate. The current [port mapping](../../strix/runtime/docker_client.py#L244) publishes to the daemon's loopback. A separate controller network would have a different loopback. Sharing this namespace means that network rules based solely on source address cannot distinguish the two outer services. No host gateway or public route is needed for this rehearsal. The accepted OrbStack gateway and public egress policy remain Phase 1C decisions.

## Local input contract

- [compose.yaml](compose.yaml) has no build steps, forces `pull_policy: never` on both services and requires two explicitly selected local images. Use a unique Compose project for each independent environment. The project name scopes the volumes and supplies the expected daemon label. Do not reuse stale volumes from another environment.
- `STRIX_DIND_IMAGE` must identify a reviewed, locally available Docker 29 DinD image for the actual guest architecture. Verify the [CLI image's Docker group](https://github.com/docker-library/docker/blob/master/29/cli/Dockerfile) and the [DinD image layout](https://github.com/docker-library/docker/blob/master/29/dind/Dockerfile) against that exact image. The manifest invokes the daemon binary directly with a single Unix listener. The [stock entrypoint](https://github.com/docker-library/docker/blob/master/29/dind/dockerd-entrypoint.sh) can also add TCP listeners. Direct startup and storage-driver compatibility need a live check.
- `STRIX_CONTROLLER_IMAGE` selects the local [controller wrapper](Dockerfile.controller). The [Bake configuration](../../supply_chain/docker-bake.hcl) supplies the packaged base from this checkout, including the reviewed wheel and its locked runtime dependencies. The wrapper adds the Docker CLI, inference marker and preflight. The controller and network wrappers pin the same Docker 29.4.0 DinD input.
- Use a local builder. Initial acquisition can access registries and dependency sources. Compose's pull policy applies to service startup, not Dockerfile base resolution. Check inherited volumes, labels, environment, CLI configuration and entry points. Reject unexpected attachments and inherited credentials. Record IDs privately. No images or caches should be published.

## Keep the controller idle for observation

Include [compose.idle.yaml](compose.idle.yaml) as an optional final overlay for
an observation window. It runs the packaged preflight once and prints
`PREFLIGHT PASSED - controller idle` after the Docker client closes. A failed
check still exits immediately. The controller then waits for SIGTERM or SIGINT
without polling the daemon or starting an application. The message confirms
the initial check only. Observer attachment and ongoing daemon health require
separate verification.

The overlay works with the existing controller image. It leaves mounts, network
and permissions unchanged. The dedicated Docker socket remains accessible for
the lifetime of the controller. Stop the controller after observers detach.
Omit this overlay to retain the default one-shot behavior.

## How failure is handled

1. Compose waits for a successful daemon version response over the intended Unix socket. A missing image or unhealthy daemon should prevent controller startup.
2. [The controller check](check_boundary.py) requires a non-root identity, the expected CLI, no default socket, zero effective capabilities and the Linux no-new-privileges bit. It checks the socket's type, root ownership, supplementary group and mode before connecting.
3. [Docker selection](../../strix/runtime/docker_connection.py) recognizes `STRIX_DIND_PROJECT` or the dedicated socket address. It requires both, rejects conflicting context or TLS settings and contacts only that Unix endpoint. It reads engine metadata and requires exactly one matching `io.strix.dind.project` label. Both the [CLI](../../strix/interface/utils.py#L1626) and [backend](../../strix/runtime/backends.py#L43) use this connection helper. There is no fallback to another context upon failure.
4. The check pings the verified service and closes its client. A successful one-shot check does not stop the daemon. After a later rehearsal, verify both services have stopped and account for retained project volumes. Never use global cleanup against the workstation engine.

## Verification record — Phase 1A

The local rehearsal used OrbStack on macOS, Linux arm64, Docker CLI and engine 29.4.0, Compose 5.1.2 and Docker SDK 7.1.0. The Docker and Python base image IDs began with `a6dd5322747a` and `bb1f2fdb1065`. The final local controller image ID began with `81a07f06cf7d`. No images were published.

The test base contained the checkout's Docker connection module and hash-checked wheels selected from the lockfile. It did not include a working Strix application. The same [controller layer](Dockerfile.controller), [preflight](check_boundary.py) and [Compose configuration](compose.yaml) under review were used. BuildKit warned about empty defaults for the two required image arguments. Both were explicitly supplied to avoid an implicit upstream image choice.

| Check | Observed result |
| --- | --- |
| [Connection tests](../../tests/test_docker_connection.py) | 24 passed offline, including marker mismatch, missing socket, context conflicts and rechecking the daemon marker. Three CLI and full backend integration cases were excluded from the minimal fixture. Ruff lint and format checks passed for the changed Python files. |
| Effective roles | The privileged daemon had only the two project volumes, network mode `none` and no published ports. The non-root controller had effective capabilities zero, no new privileges, a read-only root and only the socket volume mounted read-only. The socket was owned by 0:2375 with mode 0660. The engine IDs differed. |
| Negative controls | Wrong project, wrong socket, absent socket and a stopped daemon with its socket volume still attached each returned status 1. The correct controller returned 0. No TCP daemon listener was observed. |
| Loopback | The controller and daemon reported the same network namespace. A nested, unprivileged, mount-free HTTP fixture published solely to daemon loopback returned its expected marker to the controller. Mac loopback, an outer peer via the host gateway and a nested peer via its bridge gateway refused the connection. The daemon's OrbStack hostname did not resolve on the Mac. |
| Shutdown | The nested fixture was removed and the remaining nested inventory and TCP listeners were empty. Project containers and both scratch volumes were removed and their absence checked. |

This evidence covers the disconnected layout and the selected connection code. The credential-bearing controller, real proxy, connected networking and full application were outside the rehearsal. Repeat the checks when image inputs or namespace policy change.
