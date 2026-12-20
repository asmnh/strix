# Strix hardening roadmap

**Status — proposal for review.** This fork starts at [upstream commit 352d8da](https://github.com/usestrix/strix/commit/352d8da049f565b261fb0d9c90e52542358e51be). All phases are pending. The [implementation plan](HARDENING-PLAN.md) defines the work, evidence and release criteria. The README below the fork notice still describes upstream behavior.

## What this fork is for

An operator should be able to give Strix a copy of a project, access to a private model and a small set of approved services. A run should leave the workstation's files, credentials, Docker daemon and other services alone. The operator should decide which results leave the run environment.

The initial scope is one operator working with their own projects and targets. Only small and medium changes are proposed. A controlled target lowers the likelihood of hostile input. Dependencies, generated documents, redirects and saved state can still cause accidental access, so the design keeps permissions separate from content.

## Proposed milestones

| Phase | Outcome | Evidence required to finish |
| --- | --- | --- |
| 0. Agree on the boundary | Record the exact inputs, exports, services and retained features. | A reviewed example containing only fictitious identifiers and an inventory of current access. |
| 1. Contain the controller | Put the CLI and its Docker daemon in a disposable Linux VM. | A clean guest rehearsal with host sharing disabled and independent checks of allowed and denied access. |
| 2. Minimize communications | Remove analytics and online updates. Use private inference exclusively. | No unexpected connection attempts during synthetic startup, work, errors or shutdown. |
| 3. Protect files and credentials | Separate source, scratch space, run state and exports. | Original files unchanged, no automatic secret persistence, no additional permissions on resume. |
| 4. Harden retained features | Use per-run proxy keys, resource limits and bounded input handling. | Safe failure checks for each retained feature and compatibility checks for local reporting. |
| 5. Control dependencies | Freeze reviewed artifacts, delay routine updates and document exceptions. | Inventory, integrity checks, offline startup and a verified rollback to the previous set. |
| 6. Verify the combined environment | Repeat the isolation checks with the packaged fork. | A redacted evidence record tied to exact artifacts and policy, including failures and untested cases. |

## Proposed isolation boundary

The workstation provides a reviewed snapshot and optional read-only instructions. A short-lived guest owns the controller, Docker daemon, sandbox, temporary files and credentials. Only the controller needs the model credential. A separate export step copies out selected reports and proposed patches. The guest is then discarded.

Use an existing virtual network or firewall outside the guest to limit reachable destinations. If that facility is unavailable, keep verification on an isolated network with private test doubles. Defer connected operation until the required boundary exists. A shared workstation Docker socket or a privileged nested daemon on the workstation would undermine this design.

## Review decisions

These are proposed defaults. The identifiers also appear in the [implementation plan](HARDENING-PLAN.md). Reviewers can accept, change or defer each independently, subject to the isolation prerequisites.

| ID | Proposed choice | Cost or trade-off |
| --- | --- | --- |
| D01 | Use one disposable Linux VM per run with its own Docker daemon. | Extra startup time and storage. No nested Docker requirement. |
| D02 | Copy in reviewed inputs and copy out selected reports and patches. No live shared directories by default. | Less convenient than viewing live logs on the host. |
| D03 | Use an existing external network policy with explicit destinations. Start with a disconnected lab. | Connected use depends on suitable infrastructure. |
| D04 | Require a private endpoint for every inference path. Reject implicit provider defaults, public fallbacks and missing configuration. | Some optional model features may need to stay disabled. |
| D05 | Delete first-party analytics, update checks, self-update and upstream installer entry points. Keep local usage and budget accounting. | Maintenance becomes deliberate and manual. |
| D06 | Start with local headless use. Exclude cloud, relay, external search, automatic MCP loading, remote Git acquisition and viewer access from the first supported profile. | Smaller feature set. Decide later which integrations deserve separate review. |
| D07 | Use short-lived credentials and private run files. Keep raw histories in the guest by default. | No automatic login reuse or durable transcript archive. |
| D08 | Work on a disposable writable copy. Disable cross-run resume initially. | Patches require review and interrupted runs may need restarting. |
| D09 | Default the proxy off. Require a fresh CA and private network before supporting it. | Proxy-dependent functions wait for that verification. |
| D10 | Bound resources and input sizes. Keep permissions independent of target text, API documents and saved state. | Large projects need explicit limit adjustments. |
| D11 | Pin the full artifact set. Propose a 14-day wait for routine releases with a documented exception for verified security fixes. | Deliberate update lag and ongoing inventory work. |
| D12 | Require external observations and a clean repeat before describing a release as isolated. | Some checks require an operator with access to the virtualization layer. |

## Limits

This proposal excludes new offensive functionality, changes to model behavior, a custom network enforcement service, a rewrite of sandbox privilege handling and a guarantee against hypervisor compromise. It does not certify third-party binaries or promise that an aged dependency is safe.

The first release claim would cover only the tested guest image, settings, feature set and network policy. A documentation commit, a clean unit test suite or a disabled analytics setting alone cannot establish that claim.
