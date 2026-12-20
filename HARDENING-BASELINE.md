# Phase 0 — Operator baseline

**Static review of [eebfc1da](https://github.com/asmnh/strix/commit/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a).** Only the README and planning documents differ from upstream `352d8da`. The workstation reports macOS on arm64. The intended runtime is Linux under OrbStack with a dedicated nested daemon. Guest architecture, effective mounts, installed software, image IDs and actual network behavior remain unverified.

This is the evidence record for [Phase 0](HARDENING-PLAN.md#phase-0--baseline-and-local-prerequisites). The tables distinguish current implementation from intended checks. No dependency installation, package build, script, test, image operation, login or scan was performed. No personal configuration or run data was read.

## Findings that change the next passes

1. **The local build and runtime select different images by default.** The [build helper](scripts/docker.sh#L7) tags `strix-sandbox:dev`. [Runtime settings](strix/config/settings.py#L209) select `ghcr.io/usestrix/strix-sandbox:1.4.2`. Both [CLI preflight](strix/interface/environment.py#L191) and [container creation](strix/runtime/docker_client.py#L204) can pull a missing image. A local build on the outer daemon also does not establish that the nested daemon has that image. Check both lookup paths against the nested daemon's approved image ID. A missing or mismatched ID should produce a local error with no registry request.
2. **The configuration writer replaces files.** [CLI persistence](strix/config/loader.py#L64) and [subscription refresh](strix/config/codex.py#L60) use a [sibling temporary file and rename](strix/utils/secret_files.py#L15). Use a dedicated writable controller directory, inspectable from the Mac, for files that change. A single bind-mounted file can prevent replacement. Reserve individual read-only mounts for stable inputs. Verify this with dummy values on OrbStack before trusting refresh or resume.
3. **A dollar budget can miss a runaway private-model run.** The [CLI](strix/interface/cli_args.py#L298) defaults to no dollar limit and [500 turns per agent](strix/config/settings.py#L15). The [budget gate](strix/core/hooks.py#L99) compares monetary cost. The [ledger](strix/report/usage.py#L145) can record zero and [price estimation](strix/report/usage.py#L306) can be unavailable. Per-agent turns do not limit aggregate work. For D10, display elapsed time, total requests or turns, active agents and whether cost is available. Start with a visible configurable elapsed-time warning and clear cancellation status. Defer scheduler changes.
4. **Cleanup is best effort.** The [session manager](strix/runtime/session_manager.py#L489) logs failed container deletion. A stopped UI cannot prove that the workload was removed. Include the run identifier and cleanup outcome in operator-visible completion or interruption status. Compare nested container inventory before and after the future cancellation check.

## Startup and lifecycle trace

| Route | Current behavior to account for |
| --- | --- |
| CLI entry | [Dispatch](strix/interface/main.py#L430) handles viewer, provider auth, completions and platform commands before ordinary scan setup. Removing platform commands must leave independent provider auth and viewer dispatch intact. Apply D04 to provider login as well as model calls. |
| Common setup | [Startup](strix/interface/main.py#L472) starts import warmup, parses inputs, starts an update check, may prompt interactively, handles the resume picker, checks Docker and the image, then validates settings. [Bootstrap](strix/interface/main.py#L398) warms the model, persists settings, prepares the run and starts analytics. Configuration may already be written when preparation fails. |
| TUI | [Interactive setup](strix/interface/tui/runtime.py#L146) can defer preflight and preparation until the user supplies a target. It has its own persistence call. [Sidecar selection](strix/interface/tui/runtime.py#L456) prefers Go source when present with a Go toolchain. A source launch may require build inputs at runtime. A packaged launch uses the bundled binary. |
| Inputs and resume | [Preparation](strix/interface/scan_setup.py#L277) collects sources, stages specs, resolves diffs, attaches a workspace and saves the run. [Resume](strix/interface/cli_args.py#L494) restores paths and instructions and checks for prior agent state. [The runner](strix/core/runner.py#L324) opens logs, agent snapshots and a SQLite message store. Keep all related files together. |
| Runtime | [Docker selection](strix/runtime/docker_connection.py#L46) can use an environment override, context or default socket. [Session setup](strix/runtime/session_manager.py#L346) builds mounts and proxy settings. [Docker creation](strix/runtime/docker_client.py#L233) handles optional devices, capabilities, gateway and ports. [MCP warmup](strix/core/runner.py#L541) can contact configured services before an explicit tool invocation. |
| Viewer | [Standalone viewer](strix/interface/viewer/cli.py#L72) constructs an authorized URL. The [server](strix/interface/viewer/server.py#L250) distinguishes the local session capability from email-gated history. Keep session checks on history, steering and approvals when removing the relay. Treat bootstrap URLs as credentials. |
| Stop or error | [Headless signals](strix/interface/cli.py#L154) mark interruption. [TUI quit](strix/interface/tui/runtime.py#L445) closes the viewer and cancels work. [Runner teardown](strix/core/runner.py#L830) settles children, sessions, MCP and Docker. [Finalization](strix/interface/main.py#L509) handles errors, report cleanup and analytics. Preserve report status and usage when removing error and completion beacons. |

## Communication inventory

These are source-visible destinations and triggers. A URL in a document or link does not establish that a connection occurred.

| Class | Trigger and destination | Decision |
| --- | --- | --- |
| Background analytics | [PostHog](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/telemetry/posthog.py#L26) and [Scarf](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/telemetry/scarf.py#L29) receive events at `us.i.posthog.com` and `strix.gateway.scarf.sh`. [Viewer beacons](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/interface/viewer/frontend/src/lib/cta.ts#L18) first go to the local viewer. | Remove senders, events, browser calls and marker. Preserve local accounting. |
| Background distribution | [Version checks](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/interface/update_check.py#L97) query GitHub or PyPI. The installer and self-update can fetch release assets. Missing images have two pull paths above. | Remove online release paths and implicit pulls. Keep local acquisition separate. |
| Commercial platform | [Viewer relay](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/interface/viewer/auth.py#L132) and managed commands use the configured app service, defaulting to [app.strix.ai](strix/config/settings.py#L272). [UI links](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/strix/interface/viewer/frontend/src/lib/cta.ts#L3) can also open public sites. | Remove account, relay, feedback and marketing flows. Rebuild and inspect shipped UI assets. |
| Inference | [Provider settings](strix/config/settings.py#L44), [dedupe and approval overrides](strix/config/settings.py#L144), preflight and [provider OAuth](strix/config/codex.py#L42) may select different destinations. [SDK tracing](strix/config/models.py#L734) is explicitly disabled. | Keep tracing off. Check effective build and launch mode before use. Remove [attribution](strix/config/models.py#L952). |
| Feature-driven | [Repository classification](strix/interface/utils.py#L1127) can make an HTTP request before [Git acquisition](strix/interface/utils.py#L1560). [Postman](strix/utils/api_spec.py#L234), [Perplexity and Exa](strix/tools/web_search/tool.py#L50), configured MCP helpers and browser navigation can contact external services. | Preserve operator-selected features. Label search separately from inference. Account for helper startup, user-selected destinations and redirects. |
| Local and internal | Nested Docker socket, proxy, TUI sidecar, viewer, configured model service, approved internal services and accepted host gateway. [Proxy fallback](strix/runtime/session_manager.py#L284) can change the traffic path. | Verify actual listeners, shared network identities and which machine each gateway reaches. Do not equate guest loopback with Mac loopback. |
| Unknown | SDK imports, browser components, source-mode Go dependencies and bundled third-party programs may have their own network behavior. | Compare idle startup with feature-by-feature activity later. Classify observed DNS and connection attempts, including denied attempts, before claiming silence. |

## Initial mount and service manifest

Proposed logical names only. Real paths, hostnames and ports stay out of version control.

| Resource | Controller | DinD and sandbox | Persistence |
| --- | --- | --- | --- |
| Controller settings and provider auth | Dedicated private directory, read/write | No mount | Operator-inspectable across launches |
| MCP settings, skills and scripts | Individually selected, read-only where possible | Only explicit workspace copies | Operator-managed |
| Run root and approval history | Private read/write storage outside the project | No mount | Retain full run trees, SQLite side files and stable paths for replay |
| Project and optional working directory | Explicit selection | Same source paths on daemon, only selected mounts in sandbox | Writes are real host changes when allowed |
| Staged clones and API specs | Named project volumes at stable paths | Same paths on daemon, only required subtrees in sandbox | Reuse for resume, no automatic pruning |
| Dedicated daemon socket | Private local access | Owned by DinD, absent inside sandbox | No workstation socket or network API |
| Image storage and build cache | Local inventory only | Dedicated daemon storage | Sensitive because of the CA key. Never publish or synchronize externally |
| Viewer and proxy | Viewer available locally, proxy accessible on the private route | No public proxy port | Verify reachability after recreation |

Use the existing OrbStack boundary. Keep public egress and accept the host gateway. Document allowed internal services locally. Check both outer and nested paths using dummy services. If existing controls cannot separate those paths, report the limitation before proposing a new policy service.

## Local build inventory

The identifiers below are abbreviated Git object IDs at the baseline commit. They identify reviewed repository inputs, not verified packages or image digests.

| Family | Input and build behavior | Freeze requirement before use |
| --- | --- | --- |
| Controller | [Python metadata](pyproject.toml#L1) `1904aaaff28a` specifies Strix 1.8.1 on Python 3.12+. [Lockfile](uv.lock) `c731332305ea` includes Docker 7.1.0, LiteLLM 1.112.2, OpenAI Agents 0.19.0 and PyInstaller 6.21.0. | Keep the lock unchanged during installation. Record platform, interpreter, uv and build backend separately. [Hatchling](pyproject.toml#L83) has no exact build requirement. The existing five-day cutoff does not implement D11. |
| TUI | [Go module](strix/interface/tui/go.mod#L3) `1ff6ec350e8a` declares Go 1.24.0, [checksums](strix/interface/tui/go.sum) `f255aec1de72`. The [wheel hook](scripts/tui_sidecar_hook.py#L22) skips editable builds, otherwise compiles the Go sidecar and embeds it in a platform-specific wheel. | Record exact Go toolchain and module set. Target the Linux controller architecture. Verify packaged sidecar selection without development tooling. |
| Viewer | [npm lock](strix/interface/viewer/frontend/package-lock.json) `529acc336516`, [static tree](strix/interface/viewer/static) `4afb9e1a0918`. [Packaging](pyproject.toml#L86) includes prebuilt assets and excludes frontend source. | Record Node and npm versions. Verify local frontend output and the files actually present in the wheel after UI changes. Source inspection alone does not establish bundle parity. |
| Optional binary | [Build helper](scripts/build.sh#L49) and [PyInstaller spec](strix.spec) `987d8b96c020` package separate artifacts. | Keep this path distinct from the wheel. Inspect bundled data and imports if retained. |
| Sandbox | [Dockerfile](containers/Dockerfile) `a2811a434488`, [entrypoint](containers/docker-entrypoint.sh) `61551a0013c7`. Two rolling base stages, system packages, floating Go and npm inputs, pipx, Git clones, remote installers and a separate [Python environment](containers/Dockerfile#L298). | Capture base and final image IDs, architecture, approved artifact versions and integrity records. Keep CA-bearing layers and caches local. The Python controller lock does not freeze these sources. |

Some downloads already have per-platform checksum checks, for example [lines 192–205](containers/Dockerfile#L192) and [221–232](containers/Dockerfile#L221). Others use a moving [bootstrap script](containers/Dockerfile#L96), [remote repository heads](containers/Dockerfile#L173) or a [versioned archive](containers/Dockerfile#L278) without comparable verification in that step. Keep the 14-day release-age policy and manual exception log separate from integrity checks. Capturing a reviewed final image is in scope. Reconstructing every historical rolling package may exceed it.

### Installation and hosted automation

| Existing reference | Local disposition |
| --- | --- |
| [Public installer](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/scripts/install.sh#L102) and [Make targets](Makefile#L29) | The installer can remove an existing installation before downloading a replacement. Exclude it from local builds. The Makefile includes dependency sync, hook setup and cleanup with side effects. Review individual prerequisites before any execution. |
| [Python setup](.github/actions/setup-python-env/action.yml#L12) and [CI](.github/workflows/ci.yml#L25) | Future local checks can cover frozen dependency resolution, static checks, Python 3.12 and 3.14 compatibility, Go checks, viewer build and wheel contents. CI uses Node 24. Its smoke steps install and invoke the package. None ran here. |
| [Binary workflow](.github/workflows/binary.yml#L45) and [release workflow](.github/workflows/build-release.yml#L61) | Separate packaging and archive inspection from uploads and release publication. Do not copy release credentials or publishing steps into the local process. |
| [Workflow lint](.github/workflows/workflows.yml#L33) | Contains external tooling acquisition. Treat as reference only. Fork Actions are disabled independently of workflow contents. |

## Compatibility checklist for later passes

All rows are **untested**. Existing test files are starting points for review, not evidence of runtime success. Use temporary dummy files, local mock services and isolated test state only.

| Pass | Fixture | Expected behavior |
| --- | --- | --- |
| 1A | Dedicated dummy daemon present, then missing. Exercise both image lookup sites. [Connection tests](tests/test_docker_connection.py) | Correct daemon and approved local image only. No fallback to workstation context or registry. |
| 1B | Local project, working directory, read-only script, extra file and disposable writable file | CLI and TUI agree on mappings. Only the deliberately writable file changes. Run state stays outside the project. |
| 1B | Local fixture Git service, staged API document, interrupted run and recreated outer containers. [History tests](tests/test_tui_resume_history.py) | Stable staged paths, edit continuity, history and usage restored. No new mounts from saved metadata. |
| 1C | Dummy internal services representing an allowed and denied destination, accepted gateway and benign public access | Record reachability by role, including any shared identity. Do not probe personal or production services. |
| 2A–B | Idle launch, preflight failure, cancellation, normal close and missing image. [Analytics tests](https://github.com/asmnh/strix/blob/eebfc1daf7a87ccbd734a9c99c1e7c4e125b354a/tests/test_telemetry_resume.py) | No analytics, update or implicit registry attempts. Usage totals and error reporting remain local. |
| 2C | Two local reports, standalone viewer, live controls and sessionless browser. [Viewer tests](tests/test_viewer_runs_gating.py) | Authorized history and local controls still work without email. No unauthorized access, relay or browser beacons. |
| 2C | Harmless skill, mock MCP catalog and mock search responses. [MCP tests](tests/test_runner_mcp.py), [skills](tests/test_cli_skills.py), [search](tests/test_web_search.py) | Discovery and explicit use remain available. Distinguish warmup traffic from a requested search. |
| 3A | Two private test doubles representing private and hosted providers. Each build default crossed with omitted, private and hosted launch values. | Six cases per interface. Check preflight, secondary paths, auth, errors and resume. No stale override or unintended provider request. |
| 3B | Fake config keys, provider token rotation, read-only MCP file and container recreation. [Config tests](tests/test_config_loader.py) | Existing autosave and refresh work, files are inspectable, and dummy secrets stay out of logs, reports and workspace mounts. |
| 4A | Local proxy health fixture and two containers using the same local image. [Bootstrap tests](tests/test_caido_bootstrap.py) | Expected shared fingerprint, private controller connectivity, visible fallback status and unchanged Mac trust. |
| 4B | Small synthetic budgets, unknown model cost, interrupted child task and mocked cleanup failure. [Budget tests](tests/test_budget_pause_policy.py) | Visible warnings and termination state even when cost is unavailable. No claim of successful cleanup after an error. |
| 5 | Local artifact inventory and disposable previous version | Verify package contents, image identity, retained configuration and rollback without registry publication or hosted builds. |

## Rollback and outstanding evidence

The source rollback point is the commit at the top of this document. The application tree is `397a12080dc2` and the container source tree is `2694ac6cc24e`. No application, image, volume or operator workspace migration took place. There is no verified runtime rollback image in this record.

Before any migration, record prior local artifact and image IDs and the effective build mode privately. Quiesce writers and make a private backup of controller settings, authentication, run databases and project volumes. Verify restoration with a disposable copy. Keep earlier data untouched until that succeeds. A first installation with no predecessor should record that fact. Never include these backups in the build context or public repository.

The next review is limited to the Phase 1A controller and daemon layout. Exact network enforcement, single-file mount behavior, all runtime checks and the optional full rehearsal remain open. No infrastructure changes are implied by this record.
