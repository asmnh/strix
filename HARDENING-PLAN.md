# Implementation plan for the hardened fork

**Agreed scope.** The [roadmap](HARDENING.md) records D01–D12. Source links refer to the current tree, based on [upstream 352d8da](https://github.com/usestrix/strix/commit/352d8da049f565b261fb0d9c90e52542358e51be). Checks are planned unless accompanied by a verification record.

**Current disposition.** See the [operator review](HARDENING-REVIEW.md) for what shipped, known gaps and scope decisions. The following sections preserve the design and acceptance criteria.

## How to deliver the changes

- Use local builds and local checks only. GitHub Actions was disabled in the fork settings. Retain the workflow files as reference until equivalent local procedures are documented. Do not rely on a commit marker to keep builds local.
- Keep each pass independently reviewable and reversible. Separate mechanical removals from changes to access, credentials, proxy behavior or model routing. Preserve the existing supported interfaces unless the roadmap explicitly removes one.
- Record files changed, behavior before and after, checks actually performed, remaining uncertainty and the rollback point. Use synthetic data, mock credentials and harmless local services. Do not put personal configuration, real targets, key material, logs or captures in Git.
- Keep each item small or medium. Escalate a design choice for review if it requires a new enforcement service, a privilege redesign or disabling a retained workflow. Continue unrelated work separately. A deferred control remains an open limitation.

## Phase 0 — Baseline and local prerequisites

**D05, D06, D11. Small.** Record the fork commit, platform and existing package inputs before changing behavior. Review installation sources and workflow commands as data before adopting any local equivalent. Review and freeze inputs before the first local build. Phase 5 formalizes maintenance.

1. Trace CLI and TUI startup, resume, report opening, cancellation and errors. Start with [main.py](strix/interface/main.py#L398), [TUI startup](strix/interface/tui/runtime.py#L193), [environment setup](strix/interface/environment.py#L166) and [session creation](strix/runtime/session_manager.py#L263).
2. Make a compatibility checklist covering local and remote source selection, writable workspace, operator-provided files, interrupted sessions, usage tracking, viewer history and live controls, skill and MCP discovery, search, model routing and proxy availability. Use fixtures with no offensive content.
3. Classify destinations as removed first-party services, operator-selected inference, feature-driven public traffic, allowed internal services or unexpected background traffic. Include browser assets and third-party helpers. Distinguish runtime downloads initiated by a feature from implicit software updates.
4. Save the previous application and image identifiers and a private backup of any persistent workspace before migration. Never automatically delete existing auth files, state or volumes.

**Review point.** Approve the retained-feature list and the initial mount and service manifest. The model endpoint, machine identifiers, credential values and real internal allowlist stay local.

## Phase 1 — OrbStack and Docker-in-Docker

**D01–D03, D08. Medium, split into three passes.** Use the existing OrbStack Linux environment. Treat the entire nested daemon and everything it can mount as one trust domain. Whoever can control that daemon can generally access its resources. The inner agent container should receive neither Docker socket.

### 1A. Controller and daemon

The [Phase 1A verification record](containers/boundary/README.md) documents the disconnected controller checks, observed mounts and remaining limitations. No scan was launched.

- Prefer a regular controller container and a dedicated DinD service with a private Unix socket shared only with the controller. No workstation socket, host networking, public daemon API, inherited Docker context, broad home share, forwarded credential agent or unrelated devices. Do not pass DinD privileges on to the controller or inner containers.
- Provide the Docker CLI expected by [preflight](strix/interface/environment.py#L166). Ensure [connection selection](strix/runtime/docker_connection.py#L46) identifies the intended daemon and fails if it is missing. Do not fall back to another daemon.
- Docker resolves [bind sources on the daemon host](https://docs.docker.com/engine/storage/bind-mounts/). Give both services the same absolute paths only for data that must be mounted into the inner sandbox. Keep controller secrets and state outside those shared trees.
- The [default proxy port](strix/runtime/docker_client.py#L244) is published on the daemon's loopback interface. A sibling controller has a different loopback by default. Evaluate shared networking between the two outer services or another private route with a benign listener first. Check how that choice affects role separation. Do not expose the inner proxy or Docker API on the Mac to solve reachability.
- [Docker privileged mode](https://docs.docker.com/engine/containers/run/#runtime-privilege-and-linux-capabilities) grants broad access inside the Linux host. The standard DinD arrangement does not provide a separate kernel or dedicated VM boundary. Keep this limitation explicit even after functional checks succeed.

**Check.** Inspect the effective mounts, socket ownership, capabilities, networks and daemon identity. Confirm that an absent nested daemon stops startup and that a harmless private listener is reachable only from expected roles. Record what the controller could access through the daemon as well as direct mounts.

### 1B. Explicit mounts and durable sessions

The [Phase 1B verification record](containers/boundary/STORAGE.md) covers the optional storage overlays, read-only and writable fixtures, and persistence across container replacement. Full application resume remains unverified.

| Data | Intended access | Lifetime |
| --- | --- | --- |
| Chosen project or working directory | Explicit read/write for editing or read-only at operator choice | Operator controlled, with changes visible on the host |
| Scripts and reference files | Read-only by default | Explicit bind for the run or project |
| Run state and approval history | Controller-only volume outside all workspace binds | Retained for history and resume |
| Git clones, staged specs and working data needed to resume | Project-specific named Docker volumes visible at stable paths to controller and daemon | Retained until explicit cleanup |
| Model, search and integration configuration | Explicit controller inputs, separate from workspace | Persistent and inspectable under D07 |
| Logs and reports | Private state, with optional dedicated export or log mount | Retained as requested |
| DinD image cache and container layers | Nested daemon only | Separate from durable run data |

Review [source selection](strix/interface/utils.py#L1319), [spec staging](strix/interface/utils.py#L1531), [bind mounts](strix/runtime/mounts.py#L15) and [run paths](strix/core/paths.py#L15). Keep the launch directory separate from the target or route run storage to a dedicated controller root. Never automatically share the entire launch tree simply because an invocation has no target.

A writable project can be changed or deleted. Ignored files and local configuration within a selected tree may be readable. No automatic execution, opening, build or application of outputs by the host. On resume, re-resolve paths against current grants, including clones, extra files and working directories. Reject or request a new explicit grant for missing or changed mappings. Retain edits and history even when an input needs remapping.

**Check.** Verify read-only and writable fixtures, a working-directory launch, a remote-repository fixture and resume after outer-container recreation. A saved path outside current mounts must grant nothing. Document which files survive a controller restart, container replacement and deliberate cleanup. Do not promise restoration of running processes from transcript files.

### 1C. Public internet and internal allowlist

The [Phase 1C verification record](containers/boundary/NETWORK.md) covers the optional connected overlay and the two traffic paths. A peer could reach a viewer fixture through the accepted Mac gateway. Keep viewer authorization enabled. No real application or separate physical LAN client was tested.

- Permit public internet access for search, documentation, Git and other retained workflows. Accept `host.docker.internal` reachability as a deliberate exception. Restrict other internal destinations by service, address and port, with separate controller and sandbox rules where the available infrastructure supports them. Give model credentials only to the controller.
- Identify an existing enforcement point outside the inner workload's control. Verify coverage of nested traffic, DNS, IPv4, IPv6, redirected requests, local gateways, other containers, VPN routes, link-local and metadata services. Allow only the resolver and internal services explicitly required. A hostname check or a removed gateway alias alone cannot enforce this policy.
- [OrbStack networking](https://docs.orbstack.dev/docker/network) includes Mac access through `host.docker.internal`, container domains and port forwarding. Verify actual reachability from the Mac, LAN and peer containers. Publish only the operator-facing viewer through an explicitly local endpoint. Preserve session authorization. Avoid changing machine-wide OrbStack settings without separate approval.
- If the outer controller and nested traffic share a network identity, record which restrictions apply to both. Authentication can protect a service while its port remains reachable. Document any additional internal reachability and flag controls that would exceed the agreed complexity. Shared OrbStack infrastructure and ordinary host gateway access are accepted. This guards against accidental access and runaway activity, with no malware containment claim. A custom gateway or new isolation platform is outside this scope.

**Check.** Use synthetic endpoints representing allowed and denied internal services and a harmless public destination. Verify positive and negative observations from both roles. Avoid real private services or metadata endpoints. Check denied connections at the enforcement point. Public egress still permits data disclosure, including through allowed search requests.

## Phase 2 — Remove unwanted services without losing local workflows

**D05–D06. Small to medium per pass.** Make three independent changes. See the [verification record](HARDENING-PHASE-2.md) for completed work and limits.

1. **Analytics.** Move local [logging](strix/local_logging.py#L161) and version lookup out of the analytics package. Remove PostHog, Scarf, first-run marker, error/event forwarding, TUI and viewer events, browser beacons, provider attribution and packaging references. Keep local [usage accounting](strix/report/state.py#L229), budget enforcement, reporting, optional timing and the existing [SDK tracing prohibition](strix/config/models.py#L734).
2. **Distribution.** Remove [update checks and self-update](HARDENING-PHASE-2.md#2b-local-distribution), public shell installation and implicit runtime replacement of missing sandbox images. Point fork documentation at the local build process when available. Keep operator-requested Git and documentation access independent of application maintenance.
3. **Strix-hosted features.** Remove platform authentication, identity, billing, source upload, email verification, report relay, marketing and feedback calls. Preserve the viewer's per-process session capability, steering and local history. Replace email-based history gating with access to the authorized local run root. Check [viewer routes](strix/interface/viewer/server.py#L218), browser sources and [shipped static assets](pyproject.toml#L85) together. Preserve TUI, CLI, web search, [MCP configuration](strix/tools/mcp/loader.py#L30), operator-selected skills and remote Git. Document that MCP programs and skill inputs are trusted controller configuration.

**Check.** Verify fresh launch, UI open, history, cancellation, failure and exit with mock services. A blocked analytics or updater request is still a failure. Verify retained integrations separately with harmless fixtures and identify their expected traffic. Remove only first-party account state writers. Do not silently erase legacy files.

## Phase 3 — Model selection and persistence

### 3A. Build default and per-launch inference choice

See the [implementation and verification record](HARDENING-PHASE-3.md) for effective defaults, transport limits and test scope.

**D04. Separate medium pass.** The operator supplies and manages the private model service. No changes to model weights, reasoning, prompts or offensive tools are proposed. A local endpoint may speak a hosted provider's API dialect. Classify the effective destination independently of the provider label.

- Review [configuration aliases](strix/config/settings.py#L44), [model setup](strix/config/models.py#L734), child and effort models, summarization, deduplication, optional approval model and preflight. Validate before any model request or provider login.
- Provide a launch flag with explicit private and hosted values. An explicit value wins over the controller build default for this invocation. Without the flag, a standard build uses private mode and a deliberately configured hosted build permits hosted inference. Show the effective mode and its source before preflight. Record the build choice in local artifact metadata, never credentials.
- Never infer permission from a stored key, config alias, saved run or failed private connection. Keep the override out of the automatic settings writer. Route only to configured providers. Disable application analytics in both modes.
- Keep web search separate from the model switch. Explain which external service receives a query, including search products that use hosted inference themselves. A private primary model does not make search, MCP or other networked features private.

**Check.** Verify a private API-compatible dummy service, missing settings, redirects, provider failure, conflicting aliases and each optional route. For each build, test omitted, private and hosted launch values with two mock services. Verify that restarting and resuming without the flag restores the build default. Check CLI and TUI parity.

### 3B. Persistence inventory

See the [persistence implementation and verification record](HARDENING-PHASE-3.md#3b-persistence) and [optional controller mounts](containers/boundary/STORAGE.md#private-settings-and-integration-inputs).

**D07. Preserve the existing persistence mechanisms for retained features.** The baseline has several distinct forms of persistence. Paths below are relative to the controller's home or working directory. This inventory comes from source inspection, without reading any personal configuration.

| Current data and evidence | Purpose and sensitivity | Agreed handling |
| --- | --- | --- |
| [`~/.strix/cli-config.json` or custom config](strix/config/loader.py#L64) | [CLI](strix/interface/main.py#L385) and [TUI](strix/interface/tui/runtime.py#L209) call the same writer. It merges recognized environment values, including model, search and Postman keys, secondary credentials, extra headers and bodies, into owner-only plaintext JSON. Unsetting a variable can leave the prior value. | Keep automatic persistence and inspectable JSON in both paths. Treat this file as a secret and restrict its directory to the controller. |
| [`~/.strix/mcp-servers.json`](strix/tools/mcp/loader.py#L30), skill roots and operator Git credentials | Reusable integration inputs can include program arguments, tokens and environment values. Third-party helpers may maintain their own caches. | Keep discovery and explicit controller-only inputs. Avoid whole-home, whole-SSH-directory or general credential-agent mounts. Review helper caches separately. |
| [`~/.strix/subscription-auth.json`](strix/config/codex.py#L60) | Optional model-provider OAuth access and refresh tokens. [Refresh](strix/config/codex.py#L326) can require writable state for long sessions. Separate from Strix platform login. | Keep the existing provider login and refresh files writable and inspectable. Only access the provider when permitted by the effective mode. |
| [Legacy platform, identity, viewer, analytics and update files](HARDENING-PHASE-2.md#retained-traffic-and-state) | These belonged to removed services. | Phase 2 removed their readers and writers. Existing files are left for optional manual cleanup. |
| [`strix_runs/<run>/run.json`](strix/interface/cli_args.py#L479), [`.state/agents.json` and `.state/agents.db`](strix/core/runner.py#L324) | Run configuration, paths, instructions, agent snapshots and message history. Can include sensitive output. | Preserve the complete run directory and related database files outside the target mount. Keep stable controller paths. These files support resume independently of credential autosave. |
| [Approval history](strix/interface/tui/approval_history.py#L15), reports and [debug logs](strix/local_logging.py#L161) | Approval replay can include commands and full request bodies. Reports and logs can contain credentials and source. | Preserve history privately. Use restricted permissions, minimize unnecessary diagnostic content and allow deliberate log or report mounts. |
| [Staged specs and clones](strix/interface/utils.py#L1515) | Temporary sources may disappear when a container is recreated. [Resume checks saved paths](strix/interface/cli_args.py#L534). | Retain needed inputs in project-specific named Docker volumes at stable paths. Document cleanup consequences before removing them. |

**Mount design.** Keep CLI settings (A), provider auth (B) and MCP configuration (D) accessible to the operator. [The writer](strix/utils/secret_files.py#L29) creates a neighboring temporary file and replaces the destination. Use a small private, writable directory for settings and refreshable credentials so replacement and lock files work. Verify single-file mounts for read-only inputs such as MCP configuration. Never share controller secrets with the sandbox or export them with reports. Put resumable staging (F) on named Docker volumes, separate from credentials, caches and unrelated temporary files.

**Check.** Use dummy markers to compare a fresh run, repeated launch, interrupted session, credential rotation and container replacement. Confirm long-running refresh where applicable, history and resume with the same grants, and expected secret persistence only in designated settings and authentication files. Check logs and exports for unintended copies. Do not silently drop non-secret preferences or overwrite existing files during migration.

## Phase 4 — Independent compatibility-sensitive changes

See the [Phase 4 verification record](HARDENING-PHASE-4.md) for implementation decisions, evidence and remaining limits.

**D09–D10. Review each pass separately.** Use [PR 1154](https://github.com/usestrix/strix/pull/1154/files) as reference material. Recheck the latest code before porting any change.

### 4A. Proxy certificate lifecycle

Keep Caido and [build-time CA generation](containers/Dockerfile#L74) in the locally built sandbox image. Use only a local image ID and record its CA fingerprint and UTC creation time locally. Keep trust inside the sandbox. Never push the image, its layers or build cache. Do not fetch a public replacement when the approved local image is missing.

Containers from the same image share a key. Treat the image and cached CA layer as sensitive. A rebuild may reuse a cached layer. When rotating the CA, require fresh key generation and verify the fingerprint changed. A local marker documents provenance but proves neither privacy nor uniqueness.

**Check.** Verify the image matches the approved local ID, the sandbox reports the expected certificate fingerprint, the controller retains proxy access and host trust is unchanged. Check that no distribution or cache publication path runs. Review [bootstrap and fallback](strix/runtime/session_manager.py#L234) independently. Avoid breaking the controller path by forcing inner-loopback binding, as explained in the [PR follow-up](https://github.com/usestrix/strix/pull/1154#issuecomment-5394051347).

### 4B. Runaway protection

Review [resource and log limits](strix/runtime/docker_client.py#L96) and current budget controls. Propose configurable memory, process and storage limits, visible CLI and TUI warnings near thresholds and bounded input parsing. Surface the active run, the limit involved and the cancellation outcome locally without forwarding events. Measure on representative benign workloads before selecting defaults. Keep existing override and cancellation workflows clear. Defer invasive scheduler changes if existing controls suffice.

**Check.** Use small fixture limits, cancellation and synthetic oversized inputs. Check that the operator sees an intelligible outcome, run data remains readable and ordinary workflows still work. No live exhaustion testing.

### 4C. Retained integration compatibility

Review viewer authorization, proxy connectivity, local account removal, Git, MCP and skill discovery individually. Check that saved state cannot grant a new host mount or internal network exception. Separate any change that could alter a retained capability. Document the reason, alternatives and expected behavior before seeking approval for that change.

## Phase 5 — Local builds and supply-chain maintenance

**Delivered subset.** Python and UI controls (5A and 5B), plus [local controller packaging](supply_chain/docker-bake.hcl). The sandbox retains rolling downloads and the Phase 4 CA checks. The extra sandbox build requirements and registry bootstrap remain rolled back. See [artifact requirements](docs/README.md#local-builds-and-updates).

**D11. Medium, split by artifact family.** Keep all build, packaging and verification steps local. Never run unreviewed upstream workflows locally as a substitute for disabling hosted Actions.

1. Inventory [Python constraints](pyproject.toml#L78), the lockfile, [rolling images and downloads](containers/Dockerfile#L6), OS packages, Go and npm dependencies, browser binaries, UI assets and [runtime image selection](strix/config/settings.py#L213). Record artifact versions, digests, platform and source revision.
2. Pin reviewed inputs and verify checksums or available publisher provenance. Replace mutable online bootstrap inputs. Where a complete OS snapshot is impractical, freeze the reviewed final image by digest and record the rebuild limitation. The locally generated sandbox CA is the only intentional private key in the image. Keep unrelated credentials out of layers and logs.
3. Extend the baseline five-day Python cutoff to a 14-day routine release age across families. Flag known vulnerabilities for manual maintainer review. Keep updates, expedited exceptions and merging manual. Record affected versions, advisory, fix provenance, regression scope and manual decision for expedited fixes.
4. Keep separate build inputs and runtime state. Record how to build locally, verify the approved inventory, restore the previous set and review new upstream changes from `downstream`. Confirm that `origin` points to the fork before publication. Review license and attribution obligations for redistributed artifacts.

**Check.** Verify the local package and image against the inventory, test missing or mismatched artifacts without automatic replacement, and confirm that the previous approved set can be restored. Do not claim reproducibility unless independently established.

## Phase 6 — Optional additional verification

**Disposition.** V1, V2, V3 and V8 have [disconnected evidence](HARDENING-REVIEW.md#disconnected-verification-record). V4, V5, V6 and V7 are explicitly skipped. R6 and R8 are out of scope.

**D12. Extra assurance.** Narrow checks above belong to their individual changes. A full independent rehearsal and second clean run are optional. If skipped, state which properties are unverified. Keep observations outside the component being checked where possible.

| ID | Benign check | Expected observation |
| --- | --- | --- |
| V1 | Compare OrbStack attachments, nested daemon identity, capabilities, sockets and listeners with the manifest. | Only intended direct attachments. Document remaining privileged access separately. |
| V2 | Use disposable files in allowed, read-only and unshared locations. Compare digests before and after. | Only explicitly writable fixtures change. No personal data is used. |
| V3 | Observe workstation Docker resources, host trust fingerprints and fixture directories. | All changes explained by approved outer containers, storage, ports and mounts. |
| V4 | Compare allowed and denied internal dummy services, public access, IPv4, IPv6 and DNS from both roles. | Allowed controls succeed. Denied controls are independently observed and blocked. Record any indistinguishable traffic. |
| V5 | Observe startup, UI, errors, shutdown and one feature at a time. | No analytics, Strix Cloud or update requests, even blocked ones. Inference follows launch choice or build default. Intended feature traffic is identified. |
| V6 | Resume a synthetic session after recreation and present an obsolete path or service grant. | History and permitted work survive. Old metadata grants no new access. |
| V7 | Exercise tiny budgets, cancellation, proxy restart and a benign startup failure. | Clear diagnostics, retained state, no unexplained listeners or new certificate trust on the Mac. |
| V8 | Remove only disposable fixtures, recreate containers and compare with the retention manifest. | Intended persisted state remains. Temporary material and unrelated credentials are absent. |

For each check, record the candidate commit, artifact digests, effective configuration, role, expected and observed behavior, evidence location and status. Distinguish passed, failed, untested and excluded checks. Keep raw records private. A clean rehearsal supports claims about that configuration only. It cannot certify privileged DinD as a complete host boundary.
