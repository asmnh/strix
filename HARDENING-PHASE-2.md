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
