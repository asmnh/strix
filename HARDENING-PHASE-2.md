# Phase 2 verification record

The three passes build on [Phase 1C](containers/boundary/NETWORK.md). They use separate local commits for review. The tests use disposable state. No CLI entry point, scan, real agent, model, production sandbox or live user data is needed.

## 2A Product analytics

Removed the PostHog and Scarf code, first-run marker creation, event forwarding, UI beacons, tracking parameters and automatic provider attribution. Removed the telemetry settings group and binary packaging entries. Existing files in user homes are untouched. Explicit user-supplied request headers remain supported.

[Local logging](strix/local_logging.py) and [version lookup](strix/version.py) are independent. Local usage, budget checks, reports and optional request and tool timings remain. SDK tracing stays disabled. Treat logs and run history as sensitive. Removing these senders does not establish that every third-party dependency is silent.

The viewer was rebuilt offline from its checked-in source using Node 22.22.2 and Vite 6.4.4. A disposable build image used the npm lockfile with lifecycle scripts disabled. TypeScript reported no errors. Vite warned about the bundle size. The static files are included by the existing wheel packaging rules.

- 272 distinct checks passed across the isolated Python selections, including local logging, recording and [sender regression checks](tests/test_local_recording.py), model settings, billing counters, mocked TUI setup and local HTTP handlers. Six Pydantic warnings concerned type annotations on third-party response data.
- Ruff lint and format passed across the changed Python files. Source and bundled assets were checked for the removed collection endpoints. The generic tool-renderer category named telemetry and local request log terminology do not transmit data.
- The tests used Python 3.13.12 and hash-checked binary wheels exported from the frozen lock. No external network or Docker socket was available to the tests. Tests that call the main CLI or start a scan were excluded. A true launch-to-exit traffic capture remains pending authorization.

Rollback point for 2A is `b6a207ca`. Reverting this pass also restores analytics. Keep earlier revisions disconnected.

## 2B Local distribution

The CLI has no version-check thread, update prompt, restart path or self-update option. This tree no longer contains the public shell installer. Use reviewed local artifacts and manual upgrades. Preserve the previous executable, image IDs and state for rollback. The upstream [build helper](scripts/docker.sh) labels its default result `strix-sandbox:dev`. That is also the new runtime default. A tag is mutable. Select the reviewed local image ID via `STRIX_IMAGE` where possible.

Before using a new build, review the [build inputs](HARDENING-BASELINE.md) and [boundary](containers/boundary/README.md). The helper builds on the selected daemon. A workstation image is not automatically present in DinD. Transfer approved artifacts locally into the intended daemon. Never publish the image or its cache. This pass does not make the production Dockerfile reproducible or remove every build-time download. The full local build and certificate checks remain pending.

Both startup and the SDK creation override use [local inspection](strix/runtime/local_image.py). Missing images and daemon errors stop the operation. Creation passes the inspected ID, avoiding a second tag lookup. The check confirms presence only. It cannot verify provenance, or that a tag still denotes the same image between preflight and creation. No changes were made to intentional Git or documentation requests.

82 targeted checks passed offline, including [missing-image tests](tests/test_local_image.py), configuration, Docker selection, argument parsing and resume. Mock Docker clients confirmed neither pull API was called, including when an image disappeared after preflight. The installed SDK source was inspected for its inherited fallback. No real sandbox was created. Rollback point for 2B is `d77f172f`.

## 2C Local services

Removed the Strix platform client, login, installation identity, billing, source upload, completion entries and managed service guides. Removed viewer email verification, feedback, marketing links, report delivery and its encrypted PDF generator. The relay was the only caller of that generator. Local Markdown, JSON, CSV and SARIF reporting remain. The model subscription login is a separate integration and remains available pending Phase 3.

### Viewer access

Treat the bootstrap URL and cookie as secrets. The [viewer server](strix/interface/viewer/server.py#L218) requires its own session for the history count, list, capabilities and individual records. A session can read **every eligible sibling run** under the launched run's parent, including transcripts and associated local approval history. Use separate roots for separate audiences. Keep the listener private. The per-port cookie names prevent accidental session collisions, but cookies are host-scoped. Avoid untrusted services on the viewer hostname.

- Named runs must be direct children with a regular run record. Listing and selection reject symlinked runs and known linked replay files. These checks assume a trusted controller-owned directory. They do not prevent concurrent file replacement or hard links.
- Steering and approvals stay tied to the live run. History navigation hides steering for other runs. A mismatched run name or a stopped run is rejected before delivering a message. The standalone viewer has no live handlers.
- There is no email gate or report upload. The [shipped bundle](strix/interface/viewer/static/index.html) and [browser source](strix/interface/viewer/frontend/src/App.tsx) changed together. Git, search, MCP, operator skills, CLI and TUI remain available.

### Retained traffic and state

| Feature | Operator consideration |
| --- | --- |
| Inference and model sign-in | The configured provider may receive conversation context, findings or credentials. Phase 2 does not enforce private-only inference. |
| Search and documentation | Search providers receive queries or requested URLs. Retrieved pages can contain untrusted instructions. |
| MCP and skills | Treat MCP programs, configuration and skill inputs as trusted controller configuration. A local helper can access controller resources. Remote MCP servers receive configured requests and tool arguments. |
| Git and other explicit inputs | A remote repository host can receive repository paths and configured authentication. Keep credentials scoped. Imported content and generated reports remain sensitive. |

Existing files are left untouched. For optional manual cleanup, first stop older clients, review the correct controller home and revoke obsolete platform credentials at the issuer. Remove only confirmed obsolete files from its `~/.strix/` directory, including `platform-auth.json`, `cli-identity.json`, `viewer-auth.json`, `.seen` and `update-check.json`. Local deletion alone does not revoke a remote token. Keep `subscription-auth.json`, CLI settings, MCP configuration, approval history and run data needed for repeated use.

### Verification and limits

- The final combined selection passed **338 checks** under Python 3.13 in a disposable, network-disabled container with read-only source mounts and no Docker socket. Tests used temporary files, loopback HTTP and mocks. They covered session bootstrap and separation, history, linked paths, removed routes, mock steering and approvals, resume parsing, MCP and skill configuration, search provider selection, usage and the earlier regression checks. Seven cases within those files were deselected to avoid CLI or live controller paths. Six third-party Pydantic warnings remained.
- The reduced Python lock passed offline verification. No package version was upgraded. Test images used hash-checked binary wheels. The final npm lock installed in a separate disposable builder with lifecycle scripts disabled. TypeScript and the offline Vite build passed with a chunk-size warning. The generated index and assets were compared with the checked-in copies. Ruff checks passed on all 41 added or modified Python files in Phase 2. The edited Go file passed `gofmt` inspection.
- No application entry point, browser session, scan, real agent, model, external search, remote MCP, source acquisition or production sandbox was exercised. A complete launch, cancellation, failure, exit and traffic capture still require separate authorization. Static marker checks and mock results cannot establish that all dependency traffic is absent.

Rollback point for 2C is `a3ffca4d`. Reverting restores hosted integrations and the earlier viewer policy. Keep rollback builds disconnected.
