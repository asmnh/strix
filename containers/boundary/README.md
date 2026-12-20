# Phase 1A — Dedicated Docker boundary

**Status — configuration reviewed, runtime unverified.** This is a disconnected rehearsal for the [controller and daemon design](../../HARDENING-PLAN.md#1a-controller-and-daemon). The controller's only entry point here is a read-only identity check. It starts no scan, creates no nested container and requests no model credentials. There are no project, home or workstation socket mounts. Source sharing, persistent session data and connected egress belong to later passes.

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
- `STRIX_CONTROLLER_IMAGE` must identify the local result of [Dockerfile.controller](Dockerfile.controller). Its build context is this directory only. `DIND_IMAGE` is the same reviewed local Docker image. `CONTROLLER_BASE` must already contain Python 3, the reviewed controller package from this branch and its Docker SDK, installed for the non-root user and visible in Python isolated mode. The wrapper copies the CLI and check file. It installs no packages. The [context filter](.dockerignore) excludes everything else.
- Before a build, verify both base images locally and use a local-only builder with registry access disabled. Compose's pull policy applies to service startup, not Dockerfile base resolution. Check inherited volumes, labels, environment, CLI configuration and entry points. Reject unexpected attachments and inherited credentials. Record IDs privately. No images or caches should be published.

## How failure is handled

1. Compose waits for a successful daemon version response over the intended Unix socket. A missing image or unhealthy daemon should prevent controller startup.
2. [The controller check](check_boundary.py) requires a non-root identity, the expected CLI, no default socket, zero effective capabilities and the Linux no-new-privileges bit. It checks the socket's type, root ownership, supplementary group and mode before connecting.
3. [Docker selection](../../strix/runtime/docker_connection.py) recognizes `STRIX_DIND_PROJECT` or the dedicated socket address. It requires both, rejects conflicting context or TLS settings and contacts only that Unix endpoint. It reads engine metadata and requires exactly one matching `io.strix.dind.project` label. Both the [CLI](../../strix/interface/utils.py#L1606) and [backend](../../strix/runtime/backends.py#L43) use this connection helper. There is no fallback to another context upon failure.
4. The check pings the verified service and closes its client. A successful one-shot check does not stop the daemon. After a later rehearsal, verify both services have stopped and account for retained project volumes. Never use global cleanup against the workstation engine.

## Evidence and remaining checks

The review host reported OrbStack with a Linux arm64 engine, Docker CLI and engine 29.4.0, and Compose 5.1.2. The Compose model rendered locally using placeholder image references without image resolution. It contains two services, two project volumes, a private socket, no host binds, no published ports and no external network. This verifies the declared layout only.

| Pending check | Expected evidence |
| --- | --- |
| [Mock connection cases](../../tests/test_docker_connection.py) | Missing socket, conflicting settings and incorrect, missing or ambiguous labels stop selection. A subsequent connection rechecks the marker. Ordinary contexts still work outside the profile. |
| Image and service inspection | Compare actual identities, socket mode, group, effective capabilities, mounts, daemon listeners, routes and network namespaces against the table. Check for inherited volume declarations. |
| Negative controls | With only disposable fixtures, confirm a missing daemon prevents readiness and a wrong project marker fails before any workload or image request. No fallback connection should reach the workstation. |
| Loopback | Use a harmless fixed response on daemon loopback. Confirm controller access and absence of access from unrelated peers or the Mac. Inspect both IPv4 and IPv6 listeners. No application proxy or real target is required. |
| Shutdown | Confirm the daemon has stopped and no extra project listeners or workloads remain. Record any retained volumes and clean up only the rehearsal's own resources after review. |

Live checks require reviewed local images and explicit permission to build or run the privileged rehearsal. The initial local inventory found no standard `docker:*` tags. No runtime check, build, image pull, script or test was run during this pass.
