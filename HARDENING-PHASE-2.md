# Phase 2 verification record

The three passes build on [Phase 1C](containers/boundary/NETWORK.md). They use separate local commits for review. The tests use disposable state. No CLI entry point, scan, real agent, model, production sandbox or live user data is needed.

## 2A — Product analytics

Removed the PostHog and Scarf code, first-run marker creation, event forwarding, UI beacons, tracking parameters and automatic provider attribution. Removed the telemetry settings group and binary packaging entries. Existing files in user homes are untouched. Explicit user-supplied request headers remain supported.

[Local logging](strix/local_logging.py) and [version lookup](strix/version.py) are independent. Local usage, budget checks, reports and optional request and tool timings remain. SDK tracing stays disabled. Treat logs and run history as sensitive. Removing these senders does not establish that every third-party dependency is silent.

The viewer was rebuilt offline from its checked-in source using Node 22.22.2 and Vite 6.4.4. A disposable build image used the npm lockfile with lifecycle scripts disabled. TypeScript reported no errors. Vite warned about the bundle size. The static files are included by the existing wheel packaging rules.

- 272 distinct checks passed across the isolated Python selections, including local logging, recording and [sender regression checks](tests/test_local_recording.py), model settings, billing counters, mocked TUI setup and local HTTP handlers. Six Pydantic warnings concerned type annotations on third-party response data.
- Ruff lint and format passed across the changed Python files. Source and bundled assets were checked for the removed collection endpoints. The generic tool-renderer category named telemetry and local request log terminology do not transmit data.
- The tests used Python 3.13.12 and hash-checked binary wheels exported from the frozen lock. No external network or Docker socket was available to the tests. Tests that call the main CLI or start a scan were excluded. A true launch-to-exit traffic capture remains pending authorization.

Rollback point for 2A is `b6a207ca`. Reverting this pass also restores analytics. Keep earlier revisions disconnected.

## 2B — Local distribution

The CLI has no version-check thread, update prompt, restart path or self-update option. This tree no longer contains the public shell installer. Use reviewed local artifacts and manual upgrades. Preserve the previous executable, image IDs and state for rollback. The upstream [build helper](scripts/docker.sh) labels its default result `strix-sandbox:dev`. That is also the new runtime default. A tag is mutable. Select the reviewed local image ID via `STRIX_IMAGE` where possible.

Before using a new build, review the [build inputs](HARDENING-BASELINE.md) and [boundary](containers/boundary/README.md). The helper builds on the selected daemon. A workstation image is not automatically present in DinD. Transfer approved artifacts locally into the intended daemon. Never publish the image or its cache. This pass does not make the production Dockerfile reproducible or remove every build-time download. The full local build and certificate checks remain pending.

Both startup and the SDK creation override use [local inspection](strix/runtime/local_image.py). Missing images and daemon errors stop the operation. Creation passes the inspected ID, avoiding a second tag lookup. The check confirms presence only. It cannot verify provenance, or that a tag still denotes the same image between preflight and creation. No changes were made to intentional Git or documentation requests.

82 targeted checks passed offline, including [missing-image tests](tests/test_local_image.py), configuration, Docker selection, argument parsing and resume. Mock Docker clients confirmed neither pull API was called, including when an image disappeared after preflight. The installed SDK source was inspected for its inherited fallback. No real sandbox was created. Rollback point for 2B is `d77f172f`.
