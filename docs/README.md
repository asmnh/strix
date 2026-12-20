# Strix operator manual

This fork is for local work on projects you control. Use the [quickstart](quickstart.mdx) to verify Docker selection, the [review](../HARDENING-REVIEW.md) to understand the evidence and the [CLI reference](usage/cli.mdx) for application options. These pages describe the checked-in fork. Upstream packages, examples and hosted documentation can have different defaults.

**What is ready.** Docker Buildx Bake assembles the controller locally from this checkout. The sandbox retains its separate build helper. With no arguments, Compose runs the preflight and exits. Explicit local commands support report viewing, certificate review, help and version checks. The packaged entrypoint does not launch a scan. Its disconnected lifecycle was exercised with an earlier fixture. The restored build plan has been rendered, without a new image build or application run.

## Quickstart

From a clean checkout on macOS, use a local OrbStack builder with Docker Buildx and Compose v2. The build downloads pinned bases and dependencies. The check starts a **privileged**, disconnected Docker daemon and a non-root identity check, then removes both in step 4. No model, sandbox image, target or key is needed. Use a clean shell and a disposable project name.

1. Build the controller from the repository root. Bake supplies the controller base automatically. The default build also produces the network image and a wheel. Use a different `BUILD_TAG` to keep a previous candidate.

```sh
export BUILD_TAG=candidate
docker --context orbstack buildx bake -f supply_chain/docker-bake.hcl
```

The controller is now packaged. To see the local commands without starting DinD, use `docker --context orbstack run --rm --pull never --network none "strix-controller:$BUILD_TAG" --help`. Replace `--help` with `--version` or `review-ca --help` to inspect those commands. Use `view --help` for the saved-report interface. Steps 2–4 are only for verifying a disposable Docker boundary.

2. For the disconnected check, make the matching DinD image available to Compose. Verify the image IDs and rendered manifest. Stop if the project name is in use or the base profile has a host bind, published port or external network.

```sh
export STRIX_DIND_IMAGE=docker:29.4.0-dind@sha256:a6dd5322747a95cd8e3207bd8d415a8fd20ec34e9c00f06dc019cbd912013489
export STRIX_CONTROLLER_IMAGE="strix-controller:$BUILD_TAG"
docker --context orbstack pull "$STRIX_DIND_IMAGE"
docker --context orbstack image inspect --format '{{.Id}}' \
  "${STRIX_DIND_IMAGE:?select the reviewed local daemon}" \
  "${STRIX_CONTROLLER_IMAGE:?select the reviewed local controller}"
project="strix-check-$(date -u +%Y%m%d%H%M%S)"
manifest="$PWD/containers/boundary/compose.yaml"
docker --context orbstack compose --env-file /dev/null -p "$project" -f "$manifest" config
```

3. In the same shell, check the boundary with pulls and builds disabled.

```sh
docker --context orbstack compose --env-file /dev/null -p "$project" -f "$manifest" \
  up --no-build --pull never --exit-code-from controller controller
```

Expect exit zero and `Project label, controller privileges and socket permissions match.` A failure means stop and inspect the socket, group 2375, daemon health and project label. Never substitute the workstation socket. The controller exits by design. This check does not start Strix or establish model connectivity.

4. Inspect both containers. The privileged daemon can still be running even after a successful check. Only for this **new disposable base project**, remove the two scratch volumes with the containers. Omit `--volumes` for anything whose state you need.

```sh
docker --context orbstack compose --env-file /dev/null -p "$project" -f "$manifest" ps -a
docker --context orbstack compose --env-file /dev/null -p "$project" -f "$manifest" down --volumes
```

## Local controller commands

The packaged image accepts the command directly or with a leading `strix`. The native CLI remains separate. It can select the workstation Docker engine. Neither installation silently starts the other.

| Request | What happens |
| --- | --- |
| No arguments | Run the existing Docker identity and privilege checks, then exit. The daemon can remain running until teardown. |
| `--help`, `--version`, `view --help` or `review-ca --help` | Print local information without contacting Docker from inside the image. |
| `view [RUN]` | Verify the boundary first, then open the saved report server without trying to start a browser in the container. Omitting the run selects the newest eligible report. |
| `review-ca` | Read two public files and print candidate approval JSON. No registry, Docker API, key access or trust-store write. |

For a saved report, use the same project and reviewed Compose files that own the history. The storage overlay supplies the run directory and the network overlay publishes the viewer on Mac loopback. In that existing environment the service command is `docker compose run --rm controller view` with an optional run name. Stop the viewer with Ctrl-C. The default disconnected profile has no Mac publication. A fresh quickstart project has no history. Keep the printed URL private. The standalone viewer cannot steer a session or authorize actions.

## Choose the boundary first

| Role | Authority | What to check |
| --- | --- | --- |
| Mac and OrbStack | Outer Docker engine and shared Linux VM | Confirm the context before every lifecycle action. Keep personal credentials, home directory and the workstation Docker socket out of every mount. |
| Dedicated daemon | Privileged DinD, private Docker data and socket, shared network namespace | One project per workspace. No TCP Docker listener. The daemon may see the approved project and staging. Its privilege is a residual risk to the VM and other workloads. |
| Controller | UID/GID 65532, supplementary Docker group 2375, no effective capabilities, no new privileges, read-only root | The socket directory is read-only. The API still grants control of the nested engine. The CLI, TUI backend, provider clients, local Git and MCP subprocesses belong to this trust domain. |
| Inner session | Selected project paths, per-run staging and sandbox tools | The application requests network administration and raw sockets. Some mounts can require further privileges. Check actual device and mount settings. Do not equate this role with the inert verification container. |

[Docker selection](../containers/boundary/README.md) requires the dedicated socket and project label together. Outside this profile, normal Docker discovery still exists. Running a native CLI on the Mac changes which files and engine it can use. The helper is useful before exposing credentials. It neither constrains future API requests nor certifies the daemon.

## Local builds and updates

Run the [quickstart build](#quickstart) from a clean tree. The default outputs are `strix-controller:candidate`, `strix-network:candidate` and the wheel with `SHA256SUMS` under `build/candidate/`. The package stage stays internal. To build just the controller and its inputs, append `controller` to the Bake command. No sandbox or application process starts during packaging.

**Start with an inventory.** Record revision, architecture, tool versions, source digests, lock hashes and resulting local image IDs. Use clean local build contexts, no unrelated secrets or workstation configuration. The 14-day routine delay is a review policy. It is only partly enforced. Check age at promotion and decide security exceptions manually. Keep a previous approved set and compatible state backup. GitHub Actions remains disabled on the fork. Recheck that setting on a new fork.

| Component | Current input contract |
| --- | --- |
| Python | Python 3.12 or newer, [uv.lock](../uv.lock), two-week resolution cutoff and pinned Hatchling. The [wheel recipe](../supply_chain/Dockerfile.wheel) downloads the five [hash-verified build wheels](../supply_chain/build-requirements.txt) and checks the rebuilt viewer and platform TUI digest. Bake supplies `SOURCE_DATE_EPOCH`. |
| Viewer and TUI | [Viewer](../supply_chain/Dockerfile.viewer) uses the frontend directory, npm lock and disabled install scripts. [TUI](../supply_chain/Dockerfile.tui) uses the Go module directory and checksums. Both recipes acquire dependencies before disconnected compilation. The static viewer is checked in. Rebuild and review generated files together with changes to source or locks. |
| Controller | [Bake](../supply_chain/docker-bake.hcl) passes the wheel to the [package stage](../supply_chain/Dockerfile.package) and supplies that result directly to the [controller wrapper](../containers/boundary/Dockerfile.controller). No separate Strix base image is needed. The package checks Python dependencies and Git. Verify SSH, HTTPS transport and CA roots if needed. |
| Sandbox | [scripts/docker.sh](../scripts/docker.sh) remains the original style of single sandbox build. It requires the non-secret `STRIX_CA_BUILDER` alias and accepts an optional tag, default `dev`. It uses the selected Docker engine and the repository root as context. The [Dockerfile](../containers/Dockerfile) still downloads rolling components. Keep the image, CA key and caches local. No separate pre-CA base or bootstrap script is required. |
| Dedicated engine | An image in the outer engine is absent from a new inner engine unless explicitly provisioned there. `STRIX_IMAGE` defaults to `strix-sandbox:dev`. Startup fails on a missing local image. Never substitute a public image or approve a tag alone. |

**Fresh development environment.** [Make](../Makefile) assumes preloaded packages, a local interpreter and toolchains. Checking the lock does not populate caches. `make install` and `make dev-install` permit the editable build of `strix-agent` while keeping dependency builds disabled. The pinned Hatchling backend and its dependencies must also be available offline. See [contributor notes](contributing.mdx) before using `make setup-dev`. No automatic installer, package refresh, application update check or self-update is provided. Review changes from `downstream` separately. `origin` is the fork.

### Certificate approval and rotation

1. Choose an opaque local builder alias, not a hardware identifier. The final image contains a shared private interception key and a public marker at `/app/certs/ca.json`. Keep its trust inside that sandbox.
2. Record the full local image ID and independently verified DER SHA-256 from the reviewed build. Compare the public certificate with the bundle as described in the [approval schema](../HARDENING-PHASE-4.md#4a-local-proxy-certificate). To avoid transcribing the marker, use a directory containing only `ca.json` and `ca.crt`. The native interface is `strix review-ca DIRECTORY --image-id ID --fingerprint SHA256`. The packaged command accepts the same arguments with the directory visible read-only inside the controller. Use the full `sha256:` image ID and 64 lowercase hex characters for the certificate digest.
3. Review the printed JSON. The checker validates marker fields, certificate dates and fingerprint. It cannot verify the origin of the supplied image ID. Keep the reviewed record privately as `sandbox-approval.json` under the active controller settings directory. The checker never saves or replaces it. Existing records remain valid. Never redirect output directly over a trusted record since the shell can truncate the destination on failure.
4. At creation the code checks the approved ID, marker, fingerprint and certificate validity before starting the container. Stop on mismatch. Never edit approval merely to silence a failure.
5. For rotation retire old sessions and use a fresh CA layer. `STRIX_PREVIOUS_CA` is the previous lowercase fingerprint. Verify a different fingerprint and record a new approval. Cached keys can survive a rebuild. If a key leaked, treat every copy and session sharing it as compromised.

## Workspace and retention

Read the [storage manifest](../containers/boundary/STORAGE.md). Start with base and storage, then select only the overlays needed. Review the merged configuration, including bind sources, before granting access. Compose interpolation inputs are not automatically forwarded as application environment variables. Keep real environment files outside all project trees.

| Resource | Location and default | What survives recreation |
| --- | --- | --- |
| State | `controller-state` at `/var/lib/strix/state`, also controller HOME with storage | Run history, reports, approvals, caches and default `.strix` settings |
| Staging | `/var/lib/strix/staging` shared by controller and daemon | Editable `strix_repos` and read-only spec inputs under `strix_api_specs`, grouped by run |
| Project | `STRIX_PROJECT_DIR` at `/work/project` on both services, read-only by default | Original host files. `STRIX_PROJECT_READ_ONLY=false` permits immediate changes and deletions. Use a disposable checkout for edits. |
| References | `STRIX_REFERENCE_DIR` at `/work/references` on controller only, read-only | Originals stay on host. Selected copies may persist in session data. |
| Private settings | Optional `STRIX_SETTINGS_DIR` at `/var/lib/strix/settings`, existing dedicated writable directory with mode 0700 | Config, provider auth, lock, default MCP file and image approval move here. Previous files are not migrated automatically. |
| Separate MCP file | `STRIX_MCP_FILE` at `/etc/strix-mcp.json`, read-only | Host file persists. Recreate the controller after replacing the file. |
| Engine and temporary storage | `daemon-data`, `daemon-socket` and controller `/tmp` | Engine data survives ordinary recreation. The socket is live only while served. Temporary files in the controller tmpfs disappear. |

The storage initializer touches only the state and staging volume roots. Check UID permissions and canonical paths on the host. A read-only tree can disclose ignored files and credentials. Existing metadata protection is selective. Review all writable output before reuse, including scripts, links, editor configuration and build files.

## Model permission and secrets

The [inference rules](../HARDENING-PHASE-3.md#3a-inference-policy) apply before preflight. Check the displayed mode and its source each time. Use [private models](llm-providers/local.mdx) by default. Hosted provider pages are optional references.

| Controller build | No flag, including resume | `--inference-mode private` | `--inference-mode hosted` |
| --- | --- | --- | --- |
| Standard or absent marker | Private | Private | Hosted permitted |
| Deliberate hosted build | Hosted permitted | Private | Hosted permitted |

The build argument `INFERENCE_MODE` selects the marker `/etc/strix-inference-mode`. A malformed marker fails. A launch override is never saved. A provider login or refresh requires hosted permission. Strix Cloud accounts, email verification, report relay and feedback are removed.

- Review `STRIX_LLM` and one explicit `LLM_API_BASE`. Private mode requires a bare or `openai/` model identifier and compatible native HTTP transport. Check secondary effort, deduplication and approval routes as well. A protocol name does not identify who operates the server.
- Accepted destinations include loopback, RFC 1918 IPv4 and IPv6 unique-local literals. `localhost` resolves to controller-side loopback. `host.docker.internal` uses the confirmed numeric gateway. Private requests reject arbitrary DNS names, environment proxies and redirect handoffs. TLS must validate the pinned address. HTTP is cleartext. The network overlay has narrower IPv4 connectivity.
- [Settings](advanced/configuration.mdx) automatically persist recognized values in `cli-config.json`, including plaintext keys, custom headers and body options. Unsetting a shell variable may leave its previous value on disk. Inspect the active file privately. Use different files for different providers. Dedicated `--config` paths must be separate JSON files directly in the active settings directory.
- Provider tokens in `subscription-auth.json`, refresh locks and saved approvals are sensitive. Protect backups as carefully as live state. Repair malformed or linked stores privately. Never replace a live credential directory with a project bind.

## Network and external services

The base and storage-only profiles have no external network. The optional [network overlay](../containers/boundary/NETWORK.md) requires its own local daemon image, confirmed `STRIX_GATEWAY_IPV4` and separate `STRIX_RESOLVER_IPV4`. Inspect the effective rendered configuration. No check in the quickstart verifies connected traffic.

| Channel | Decision and residual exposure |
| --- | --- |
| Service grants | `STRIX_CONTROLLER_TCP` and `STRIX_SANDBOX_TCP` contain numeric IPv4 and TCP port pairs. The controller shares a role with the daemon. Reserve model services for that role. Review `STRIX_DENY_CIDRS` for VPN and publicly numbered internal routes. |
| Public IPv4 and Mac gateway | Allowed by design. The gateway exception precedes general internal denies. Protect local services with authentication. Embedded DNS, the selected resolver and public services can learn request metadata. Reassess after VPN or routing changes. |
| Search and external APIs | Exa may receive queries and URLs. Perplexity may use hosted inference for search even in private model mode. Remote Git receives repository requests. Live Postman lookups disclose collection identifiers and use the configured key. Omit unneeded credentials. |
| [MCP](integrations/mcp.mdx) and [skills](advanced/skills.mdx) | Local stdio programs execute with controller authority. Remote tools receive arguments and configured authentication. Explicit MCP file selection takes priority over `STRIX_MCP_CONFIG` and the settings default. Review skill overrides and helper binaries before enabling discovery. |
| Logs and dependencies | First-party product telemetry and automatic update calls were removed. The per-run [`strix.log`](../strix/local_logging.py#L161-L187) appends across invocations. `STRIX_DEBUG` changes console verbosity. [Request records](../strix/llm/request_log.py#L1-L15) can include provider IDs, timing, sizes and cost. Protect prompts, outputs, viewer history and Docker logs too. Third-party traffic has not been ruled out. No secret-bearing URLs in Git, instructions or shared logs. |

## Sessions, reports and recovery

**Before a session.** Verify the active daemon, local image approval, readable inputs and writable destinations. Review the [CLI](usage/cli.mdx), [modes](usage/scan-modes.mdx) and [instructions](usage/instructions.mdx). The interactive TUI, non-interactive interface and browser viewer share controller settings. An existing command example assumes the application has already been provisioned in the intended environment. A plain invocation from a Mac checkout does not use this Compose boundary automatically.

**During a session.** Use the [limits overlay](../containers/boundary/compose.limits.yaml) for optional memory, PID, CPU, shared memory, storage and log controls. Blank resource caps generally defer to Docker. Storage depends on the backing driver. The existing per-agent turn default is 500. A dollar ceiling may never trip with missing prices. Review pricing and activity independently. The [limit record](../HARDENING-PHASE-4.md#4b-runaway-protection) explains 30-second samples, 80% and 100% notices, and the latest 32 entries in `limits.json`. Selected input files default to 16 MiB each and workspace uploads to 64 MiB total. These limits do not bound mounted trees or accumulated history.

**Inspect results.** Dedicated runs live under `/var/lib/strix/state/strix_runs/<run-name>`. Native runs use `./strix_runs`. Check `run.json` for completion and cost before interpreting the exit status. Headless exit 2 indicates qualifying findings, 1 indicates an error and 0 can still include findings below the selected threshold. Review the Markdown report, individual findings, `vulnerabilities.json` and `findings.sarif` where generated. Keep `.state` private. Export only reviewed copies.

**Viewer and proxy.** A [viewer session](usage/viewer.mdx) can expose history and live controls. Protect the entire URL, cookie, browser profile and terminal output. The published viewer uses Mac loopback on `STRIX_VIEWER_PORT` (default 18983). An OrbStack peer may still reach the listener through the gateway. A [proxy](tools/proxy.mdx) address on the nested daemon's loopback is not a Mac publication. A pass-through warning can mean capture is absent. Treat pending cleanup as unconfirmed.

**Resume.** Preserve the same Compose project, state and staging together. Restore the original grants and review the inference mode again. `--resume` selects existing history and cannot be combined with fresh targets. The interactive picker can select a run. Headless resume needs a name. Missing staging or changed grants can stop restoration. A matching path cannot detect a different tree placed at the same location.

**Stop and recover.** Inspect the selected engine for leftover workloads and the outer project for running services. Ordinary Compose teardown retains named volumes. Removing volumes destroys state, staging and engine data while leaving host binds in place. Never use global prune for session cleanup. For rollback use the previously recorded compatible artifacts and state, recheck the CA approval and repeat the boundary check. Retire any exposed key instead of restoring it.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| Controller exits immediately | Expected after the preflight success message. Otherwise inspect health, identity, privileges and local input IDs. |
| Image missing or approval rejected | Check which daemon owns the image and which settings directory holds the record. Inspect the marker and public certificate independently. |
| Private model fails | Check displayed mode, explicit base, endpoint ownership, aliases, allowed numeric address, TLS and controller-only route. Avoid enabling hosted inference as an automatic fallback. |
| Project is read-only | Inspect both outer binds and the selected project grant. Never broaden unrelated mounts to fix an ownership problem. |
| History missing | Check the Compose project, active state volume, staging, run root and any native working-directory difference before recreating anything. |
| Viewer unreachable | Check whether publication was selected, the port matches, and the authorized URL belongs to this process. Keep the token private. |
| Offline setup fails | Check the interpreter, cached backend wheels and dependency wheels for your platform and selected groups. See [contributor notes](contributing.mdx). |

For design history see the [roadmap](../HARDENING.md) and [implementation plan](../HARDENING-PLAN.md). For verification limits see the [operator review](../HARDENING-REVIEW.md). The full network, application, resume and cleanup exercises were intentionally omitted from this pass.
