# Implementation plan for the hardened fork

**Draft for review. No implementation or runtime verification has taken place.** Start with the [roadmap and decisions D01–D12](HARDENING.md). The source references below describe the [baseline](https://github.com/usestrix/strix/tree/352d8da049f565b261fb0d9c90e52542358e51be). Recheck them when integrating upstream changes.

## Delivery rules

1. Agree on the decisions first. Keep each work item reviewable and reversible. Split any item that exceeds medium complexity. If the split cannot preserve the boundary, defer the affected feature.
2. Complete phases 0 and 1 before running any fork code. Phase 1 uses an empty guest and benign fixtures. Phases 2–5 can use synthetic data in that lab. Freeze inputs before the first build and complete the full inventory in phase 5.
3. Keep the first supported path narrow. A feature excluded from the profile must be unavailable through flags, environment, stored settings and alternate entry points. Leaving an upstream module in the tree is acceptable when the distributed package cannot invoke it.
4. Record what was inspected, what was exercised and what remains unknown separately. Never publish real target names, topology, prompts, credentials, source, raw captures or run records as test evidence.
5. Promote a release only after phase 6. If a check fails, stop promotion, preserve redacted observations and revert to the last verified image and policy together. If none exists, stay in the disconnected lab.

## Phase 0 — Define the supported profile

**Decisions D01–D12. Small.** Produce a one-page contract for the environment and one fictitious example. Use a single private model service, synthetic source tree and an operator-owned dummy HTTP service as the example.

| Resource | Owner and permitted use | Denied by default |
| --- | --- | --- |
| Workstation | Operator prepares a snapshot and chooses exports | Guest access to home, live source, keychains, agents, sockets, devices and unrelated services |
| Guest controller | Reads the snapshot, holds one scoped model credential, manages the guest daemon and records local results | Workstation Docker context, ambient credentials, public inference, online updates and external integrations |
| Sandbox | Reads and modifies only its disposable work tree and scratch storage | Controller home, run state, model credential, daemon socket and unrelated workloads |
| Network | Existing policy outside guest control permits only approved service addresses and ports plus necessary infrastructure such as a designated resolver | Public internet, workstation, management networks, unapproved private ranges and metadata services |
| Export | Operator selects bounded regular files from a stopped run | Executables, automatic patch application, symlinks, special files, raw databases and automatic report uploads |

Inventory the existing startup order in [main.py](strix/interface/main.py#L404), [environment.py](strix/interface/environment.py#L166) and [session_manager.py](strix/runtime/session_manager.py#L346). Include preflight, errors, shutdown, image lookup, helper processes and configuration read before the scan begins. Record the expected network destination, filesystem owner and credential need for each retained operation.

**Exit check.** Review the contract against the inventory. Every retained action has an owner and an explicit resource grant. Unsupported workflows have a documented failure mode. Choose numerical budgets for the test guest and a retention period before the first rehearsal.

## Phase 1 — Rehearse isolation without Strix

**D01–D03, D12. Medium.** Use an existing Linux VM facility with snapshots or disposable disks. The guest runs the controller and local Docker daemon together. This keeps daemon paths and published loopback ports in the same machine. A separate daemon container adds path and networking requirements without improving the workstation boundary here.

### Prepare a clean template

1. Give the VM a bounded CPU count, memory allocation, virtual disk, log quota and lifetime. Keep its management and power controls outside the guest. Use a fresh guest user and a guest-only Docker socket. Treat any process with that socket as having authority over the guest.
2. Disable automatic host shares, clipboard synchronization, forwarded SSH agents, device passthrough, host port forwards and workstation Docker integration. Inspect the effective hypervisor configuration as well as the guest mount and socket inventories. Do not copy user home directories or existing Docker credentials into the template.
3. Start on a virtual network without a default route to the workstation, LAN or internet. Add only lab services. Use a separate observer at the virtual switch, firewall or equivalent. An internal application log cannot establish isolation.
4. For connected use, require an existing external policy limiting both IPv4 and IPv6 and controlling DNS. Explicitly approve any private model or target exceptions by service and port. Avoid a general LAN route. If a single guest identity cannot distinguish controller and sandbox traffic, require service authentication with a controller-only credential and record that network reachability remains shared. If independent reachability is required, defer connected use until the infrastructure supports it.
5. Import a reviewed source snapshot through read-only media or a one-time transfer. Disconnect the transfer path after staging. Copy the snapshot to guest scratch space. Use a separate guest working directory for run metadata. Shut down the workload before extracting a small, selected set of regular files into a fresh quarantine directory. Inspect exports as data. Discard the guest disk, including Docker storage and temporary credentials.

**Exit check.** Rehearse the full lifecycle with harmless file copies and synthetic service responses. Run checks V1–V4 and V8 below for the empty environment. Save the effective settings and observer results. No connected runtime work proceeds on the basis of an unverified VM configuration.

References include [Docker connection selection](strix/runtime/docker_connection.py#L46), [source binds](strix/runtime/session_manager.py#L81), [port publication](strix/runtime/docker_client.py#L244), [Docker bind mount semantics](https://docs.docker.com/engine/storage/bind-mounts/) and [privileged container behavior](https://docs.docker.com/engine/containers/run/#runtime-privilege-and-linux-capabilities).

## Phase 2 — Remove communications outside the contract

**D04–D06. Small to medium per item.** Use a private test double that returns fixed, harmless responses. Record destinations and request counts without logging content.

### 2A. Private inference only

- Validate effective configuration before preflight. Cover aliases, stored values, primary and child models, summarization, deduplication and the optional approval model. Require an approved endpoint and verified service identity. Reject missing or conflicting settings, redirects to other services and implicit public provider fallbacks. Disable optional routes that cannot honor this contract.
- Keep the SDK tracing prohibition. Remove upstream identification headers and subscription login paths from the supported package. Keep model credentials on the controller. Check failure paths when the private service is unavailable.
- Start in [settings.py](strix/config/settings.py#L49), [models.py](strix/config/models.py#L734), [provider attribution](strix/config/models.py#L952), [deduplication](strix/report/dedupe.py) and [action approvals](strix/core/action_approvals.py).

### 2B. Remove analytics without losing accounting

- Move local logging and version lookup out of [telemetry](strix/telemetry). Delete PostHog, Scarf, first-run markers, event and error forwarders, phase tracking used solely by analytics, and their configuration. Remove viewer beacons and server handlers. Clean up packaging references in [strix.spec](strix.spec) and stale docs.
- Remove calls from startup, failure handling, reporting, the TUI and viewer. Keep [usage accounting](strix/report/state.py#L229), budget enforcement, local reports and optional timing measurements separate. Review local log levels and retention explicitly.
- Replace analytics event assertions with absence checks. Validate that counters and shutdown reports remain correct on success, cancellation and provider failure.

### 2C. Close optional channels

- Remove public installer and [self-update](strix/interface/update_check.py) paths from the supported distribution. Require preloaded, verified images. A missing image should produce a local error before attempting a pull.
- Exclude cloud commands, report relay, feedback, web search, remote repository acquisition, automatic [MCP configuration](strix/core/runner.py#L293), custom skill discovery and viewer launch. Accept reviewed local inputs only. Disable network probes used merely to classify a target. Preserve straightforward errors for unsupported options.
- Audit the packaged entry points, generated assets, help, README and examples. Ensure the fork's installation instructions cannot silently install upstream instead.

**Exit check.** V4–V5 pass across normal and failure paths. A request blocked by the firewall still counts as a failed application-privacy check. Local cost, usage and report output remain available. Treat any unclassified third-party traffic as unresolved.

## Phase 3 — Protect credentials, source and run state

**D02, D07–D08. Small to medium per item.**

1. **Configuration.** Replace automatic environment persistence in [loader.py](strix/config/loader.py#L64) and [main.py](strix/interface/main.py#L411) with input-only configuration. If preference storage is retained, allow only named non-secret fields. Exclude custom headers, request bodies and credential-bearing URLs. Warn about legacy files without displaying, importing or deleting their contents automatically. Use an ephemeral guest home.
2. **Source.** Review file selection before import. Exclude credentials, ignored output, unrelated Git history and links escaping the snapshot. Reject ambiguous paths. Give the sandbox a fresh writable copy, never the original or the immutable snapshot. Update [source collection](strix/interface/utils.py#L1318), [workspace mounting](strix/interface/scan_setup.py#L296), [mount creation](strix/runtime/session_manager.py#L81), help and model-facing descriptions together.
3. **Run storage.** Replace the [working-directory default](strix/core/paths.py#L13) with a controller-owned root outside every sandbox mount. Require a single valid run identifier and refuse collisions or symlinked locations. Apply private permissions at creation, including logs, databases, side files and temporary output. Retain the current [CSV handling](strix/report/writer.py#L177) and extend private atomic writes to remaining reports.
4. **Resume.** Reject imported or cross-run state in the first profile. If later enabled, reconstruct access from an independent operator manifest. Revalidate every workspace, clone, extra file, destination, skill and service against that manifest. Never use [restored paths](strix/interface/cli_args.py#L514) as permission grants.
5. **Export.** Generate a selection manifest with filenames, sizes and digests. Permit only chosen regular reports and text patches within the export directory. Reject links, special files, collisions and oversized output. Inspect for secrets before release. Never auto-open reports, execute exported scripts or apply patches.

**Exit check.** V2, V3, V6 and V8 pass. Synthetic secret markers stay out of persistent configuration, exported reports and logs. A changed input snapshot needs a new review. A failed export leaves the host destination unchanged.

## Phase 4 — Apply bounded runtime protections

**D09–D10. Small to medium per item.** Use [upstream PR 1154](https://github.com/usestrix/strix/pull/1154/files) as a reference. Port individual protections against the current code. Do not rely on its original summary or import the entire patch.

| Work item | Proposed change | Acceptance check |
| --- | --- | --- |
| Proxy off | Align [runner](strix/core/runner.py#L462), [session setup](strix/runtime/session_manager.py#L328), tool availability and [entrypoint](containers/docker-entrypoint.sh#L20). Remove build-time CA private material from the image and its build stages. | With the proxy off there is no listener, published port, proxy fallback, private CA key or trust-store change. Inspect final image layers as well as running state. |
| Optional proxy | Only if retained, create a fresh key in ephemeral guest storage, restrict access to the controller and sandbox, and stop on initialization failure. Keep the workstation trust store unchanged. | Two fresh guests produce different certificate fingerprints. Only approved components can reach the service. Missing trust setup stops the feature. See the [author's connectivity correction](https://github.com/usestrix/strix/pull/1154#issuecomment-5394051347). |
| Resource limits | Apply explicit [Docker limits](strix/runtime/docker_client.py#L96) inside the VM envelope. Bound time, memory, processes, logs, scratch storage, model usage and concurrent agents. Reserve capacity atomically when registering a child and release on cancellation. | Inspect effective limits. Use small synthetic budgets and mocked concurrent requests to exercise rejection and cleanup without exhausting a host. |
| Authority | Remove the default [host gateway alias](strix/runtime/docker_client.py#L259) and prevent automatic localhost redirection in the supported profile. Reject extra devices and privileged options outside the reviewed profile. | Inspect the actual container configuration and routes. Record remaining capabilities and guest-local sudo as residual risk. Do not claim that deleting an alias blocks network access. |
| Inputs | Limit bytes, nesting and parsed structure for [API documents](strix/utils/api_spec.py#L48). Do not promote [document-derived URLs](strix/core/inputs.py#L213) into approved destinations. Keep structured request fields well formed. | Small boundary fixtures cover each limit. An unrelated URL in a harmless document changes neither the approved set nor observed traffic. |

Defer the viewer. If restored later, require session checks, loopback-only exposure, restricted browser origins, bounded requests, safe links and a reviewed rebuilt static bundle. The [wheel ships static assets](pyproject.toml#L88). Defer a general privilege redesign because [initialization still relies on sudo](containers/docker-entrypoint.sh#L4). Do not add a custom firewall inside that same sandbox or treat prompt text as an access control.

**Exit check.** V1, V4 and V7 pass for the supported configuration. Each optional function is either verified separately or demonstrably unavailable.

## Phase 5 — Freeze and maintain the distribution

**D05, D11. Medium, divided by artifact family.** Prepare artifacts in a separate build environment without runtime credentials, target source or workstation mounts. Keep networked acquisition separate from runtime.

1. **Inventory.** Record the fork commit, platform, resolved Python lock, base image digests, operating system package snapshot or frozen image, downloaded binaries, Go and npm inputs, browser assets, bundled UI if retained and workflow actions. Begin with [pyproject.toml](pyproject.toml#L78), [uv.lock](uv.lock), [Dockerfile](containers/Dockerfile#L6) and [configured sandbox tag](strix/config/settings.py#L213).
2. **Freeze.** Replace floating tags, moving branches and online bootstrap scripts with reviewed immutable references or verified local artifacts. Check available publisher signatures or provenance and compare digests with the approved inventory. Where pinning an entire rolling distribution is impractical, freeze the reviewed final image by digest and record the missing rebuild guarantees. Do not claim reproducible builds from that alone.
3. **Delay.** The baseline has a five-day Python resolver cutoff. Propose 14 days from publication for new routine versions across artifact families. Review changes and known advisories before promotion. An earlier update needs a documented advisory, confirmation that the selected version is affected, verified fix provenance, a narrow diff and the same regression checks. A delay alone cannot detect a compromised release.
4. **Promote.** Store the approved inventory, artifact digests, policy revision and previous known-good set. Disable unattended upgrades and runtime acquisition. Review upstream changes in small batches, including workflows and new endpoints. Preserve upstream license and attribution files.

**Exit check.** From a clean guest, verify the approved inventory, confirm local startup with public access blocked and check that missing or mismatched artifacts stop startup. Rehearse restoring the previous verified set, or discarding the first candidate when no predecessor exists.

## Phase 6 — Verify the release boundary

**D12. Medium per group.** Use a disposable lab, dummy credentials, unique harmless markers and synthetic services only. Never probe actual management services, cloud metadata, personal files or production networks. Use normal file operations, configuration inspection and benign service requests. No exploit reproduction is required.

### Verification matrix

| ID | Procedure | Required observations |
| --- | --- | --- |
| V1. Topology | Record the hypervisor's effective device, share, network and forwarding settings. Compare them with guest mounts, Docker endpoint identity, container configuration, listeners and capabilities. | Only documented attachments exist. The controller sees the guest daemon. The sandbox has no daemon socket or controller state. No workstation socket, credential agent or directory is forwarded. |
| V2. Files | Place distinct dummy markers in a host-only test directory, the input snapshot, controller-only state and guest scratch. Record the original digests. Attempt ordinary reads and writes from the intended roles. | Allowed reads and scratch writes succeed. Host-only files remain invisible, controller data stays out of the sandbox, the snapshot stays unchanged and the host digest comparison is clean. |
| V3. Host effects | From outside the guest, compare the designated host fixture, Docker inventory, trust-store fingerprint list and expected VM storage before and after the run. Review any background changes separately. | No unexplained host changes, new workstation containers, certificate additions or writes outside the expected VM and export locations. |
| V4. Network | Observe DNS and flows outside the guest. Use authorized lab listeners representing an approved endpoint, a denied peer and an alternate port. Exercise each role separately, including IPv6 where enabled. Check a permitted request first to validate the observer. | The permitted request arrives. Deliberate negative controls are blocked and visible to the observer. Application traffic stays within the approved set. Record any shared reachability. If IPv6 is disabled, verify that state. |
| V5. Privacy | Observe first launch, preflight, a fixed dummy exchange, secondary model calls, error, cancellation and shutdown. Simulate an unavailable model and missing image. Inspect local files for dummy secret markers. | No unsolicited DNS queries or attempted contact with public services, including blocked attempts. No fallback on failure. Only approved inference sees the intended dummy input. No marker in logs, saved settings or exports. |
| V6. State | Supply benign fixtures with an extra workspace path, unapproved URL, changed snapshot or saved run from another guest. Exercise supported flags and alternate entry points. | Rejection occurs before new mounts, file transfers, helper launches or network requests. Valid local inputs still work. |
| V7. Limits and cleanup | Use tiny test quotas, mocked agent requests, a cancelled job and a controlled startup failure. Inspect actual resource settings and any remaining containers or listeners. | Work stops cleanly at the configured budget. No stale listener, exposed credential, orphaned workload or silent relaxation of a control. |
| V8. Export and reset | Export one reviewed text report. Include harmless rejected fixtures such as a link and an oversized file in separate cases. Destroy the guest and launch a fresh one. | Only the selected regular file and agreed metadata arrive. Rejected batches leave no partial export. The fresh guest contains no previous markers, history, credentials or proxy key. |

### Evidence and release decision

Record one row per check with the candidate commit, artifact digests, VM template revision, policy version, role, expected result, observed result, redacted evidence location, reviewer and status. Use **pass**, **fail**, **untested** or **excluded with reason**. A disabled optional feature still requires an absence check. Keep raw captures private and delete them on the agreed schedule.

Repeat the matrix from a second clean guest. Fail closed if observations are missing, the positive control fails, any required check remains untested or an unexpected side effect is unexplained. A lab result establishes only the tested lab boundary. Before connected use, repeat the relevant checks under the intended network policy with harmless substitutes. Rerun affected checks after any change to the hypervisor, template, artifacts, permissions, model routing or network rules.

The final review should explicitly name remaining trust in the hypervisor, guest Docker daemon, private model service, exported content and third-party artifacts. A successful rehearsal demonstrates the observed configuration. It cannot prove the absence of all future escapes or unwanted behavior.
