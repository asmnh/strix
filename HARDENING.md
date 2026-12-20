# Strix hardening roadmap

**Agreed scope.** This fork started at [upstream 352d8da](https://github.com/usestrix/strix/commit/352d8da049f565b261fb0d9c90e52542358e51be). GitHub Actions has been disabled for this fork. The [Phase 1A record](containers/boundary/README.md) covers a disconnected controller and nested daemon. See the [implementation plan](HARDENING-PLAN.md) for remaining work.

## Current status

[Operator manual](docs/README.md) · [Quickstart](docs/quickstart.mdx) · [Review, advisories and evidence](HARDENING-REVIEW.md)

Phases 1–4 and 5A/5B are present. The original sandbox build remains, including its Phase 4 CA controls and rolling input risk. The [local controller packaging](supply_chain/docker-bake.hcl) was restored from Git. The registry bootstrap remains removed. V1–V3 and V8 passed within the disconnected fixture scope. V4–V7 were skipped. Additional enforcement and a full application rehearsal were dropped.

## Objective

Remove unwanted integrations and make runaway activity visible and interruptible while retaining existing local workflows. Build locally. Keep interactive and non-interactive use, writable workspaces, long sessions, resume, the browser viewer and optional integrations. Separate removal of Strix-hosted services from the operator's choice of model provider.

The initial environment is macOS with OrbStack and a dedicated Docker-in-Docker (DinD) daemon. No separate VM is planned. The controller and inner daemon must never receive the workstation's Docker socket. Explicit mounts define the intended file exchange. Anything Strix can write is untrusted when consumed outside the environment.

**Residual risk.** Ordinary privileged DinD has broad authority inside OrbStack's shared Linux environment. It cannot guarantee that explicit mounts are the only possible contact with other workloads or with the Mac. Internet access permits data to leave through approved features and other public destinations. This plan targets unwanted application communications and accidental cross-access. Access to `host.docker.internal` and the shared OrbStack boundary are accepted trade-offs. Malware containment is outside scope.

## Decision record

| ID | Agreed direction | Remaining choice or constraint |
| --- | --- | --- |
| D01 | Run the controller and a dedicated nested Docker daemon on OrbStack. No additional VM. | Prefer an unprivileged controller, a private daemon socket and no published daemon port. Confirm path and proxy compatibility. |
| D02 | Support explicit directory mounts and a deliberately selected working directory. | Mark each mount read-only or writable. Separate controller state from the target. Treat all output as untrusted. |
| D03 | Keep public internet access and the host gateway. Use existing container controls to restrict other internal destinations to an allowlist. | Record actual reachability and surface gaps. No custom firewall service. |
| D04 | Support private and hosted inference builds. An explicit launch flag overrides the build default for one run. | Standard builds default to private. Display the effective mode before preflight. Never inherit a launch override from history. |
| D05 | Delete first-party analytics, update checks, self-update and upstream installer entry points. | Preserve local reporting, usage and budgets. |
| D06 | Retain web search, MCP and skills discovery, Git acquisition, viewer, TUI and CLI. Remove Strix Cloud, platform accounts, email verification, report relay and feedback. | Preserve viewer-local authorization and distinguish model-provider authentication from Strix accounts. |
| D07 | Preserve inspectable CLI settings and automatic persistence, provider authentication, MCP discovery, run history and approval records. Use named Docker volumes for staged project inputs. | Keep controller-only files separate from the target. See the [persistence inventory](HARDENING-PLAN.md#3b-persistence-inventory) for file mount constraints. |
| D08 | Keep writable source and resume. | Restored state must fit current grants. Include working copies and staged inputs that need to survive recreation. |
| D09 | Keep build-time CA generation in the locally built sandbox image. Never push the image or its build cache. | Containers using that image share its key. Keep trust inside the sandbox and record local provenance. |
| D10 | Add inexpensive, configurable safeguards against runaway resource use. | Preserve existing workflows and measure compatibility before choosing defaults. |
| D11 | Local builds only. Freeze artifacts and use a 14-day routine update delay. | The maintainer reviews security exceptions manually. No automatic CVE updates or hosted build jobs. |
| D12 | Treat the full isolation matrix and repeat rehearsals as optional additional assurance. | Keep narrow checks with each change. Clearly label unverified behavior. |

## Sequence

| Phase | Deliverable | Review focus |
| --- | --- | --- |
| 0 | Baseline and local build inventory | Retained workflows, trust assumptions and rollback |
| 1 | OrbStack and DinD design | Mounts, ports, controller state, network policy and limits of isolation |
| 2 | [Removal of analytics, updates and Strix services](HARDENING-PHASE-2.md) | Component checks passed. End-to-end traffic verification remains pending. |
| 3 | [Build and launch inference choices, persistence](HARDENING-PHASE-3.md) | Explicit overrides, credential reuse, durable resume |
| 4 | [Independent compatibility-sensitive passes](HARDENING-PHASE-4.md) | Proxy key lifecycle, resource guards and integration regressions |
| 5 | Local artifact maintenance | Pinning, update lag, manual exceptions and offline rebuild inputs |
| 6 | Optional independent isolation checks | Evidence and limitations for the configuration actually tested |

Scope is limited to small and medium changes. Separate work that could affect capability or require a new enforcement layer for individual review. Avoid changing agent behavior, adding offensive features or silently dropping integrations. Defer a difficult item with a clear statement of the residual risk.
