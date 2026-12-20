# Phase 3 verification record

## 3A Inference policy

The [controller layer](containers/boundary/Dockerfile.controller) defaults to private. A deliberate `INFERENCE_MODE=hosted` build argument selects the hosted variant. The label `io.strix.inference-default` and read-only file `/etc/strix-inference-mode` record the same non-secret choice. The operator must control the build, image and mounts, including that file. Without the file the default is private. Unreadable or invalid contents stop selection. This is a guard against accidental disclosure, not a way to constrain a malicious operator.

| Build | No launch flag, including resume | `--inference-mode private` | `--inference-mode hosted` |
| --- | --- | --- | --- |
| Standard or unmarked | Private | Private | Hosted permitted |
| Hosted | Hosted permitted | Private | Hosted permitted |

The [shared startup path](strix/interface/main.py) displays the effective choice and its source before CLI or TUI preflight. The flag is separate from the settings schema and run record. Neither a saved credential nor an unsuccessful request changes permission. [Provider login](strix/interface/auth_cli.py) accepts the flag after `auth login`. Local status and logout remain available. Token exchange and refresh require hosted permission.

### What the guard covers

- Private mode checks the primary, effort, configured deduplication and enabled approval routes before preflight. [Provider construction and selection](strix/config/models.py) enforce the policy again for later requests, including child and summary routes. The main API base aliases use existing environment-over-file precedence. Conflicting base aliases in one effective source are rejected.
- Private requires the existing native HTTP client, with a bare or `openai/` model and explicit compatible API base. The label selects a protocol. The [destination check](strix/config/inference.py) accepts loopback, RFC 1918 IPv4 and IPv6 unique-local literals. It maps localhost to IPv4 loopback and the OrbStack gateway name to the operator-confirmed numeric address, including OrbStack's benchmark range. The [network overlay](containers/boundary/NETWORK.md) is IPv4. No arbitrary DNS names, environment proxies, redirects, separate provider adapters or subscription endpoints in private mode. HTTPS certificates must match the pinned address. Treat plain HTTP as cleartext.
- The private transport verifies the final origin and Host header. A separate endpoint does not inherit the primary key or default headers. Hosted mode retains existing adapter behavior, including the provider's own default endpoints and transport settings. Review those settings and credentials before granting permission. SDK tracing stays disabled and the LiteLLM model catalog uses its bundled copy.
- Neither mode establishes who operates a private address or whether it forwards prompts. Restrict addresses and ports separately. Keep the model service on the controller-only list. A private endpoint is not an offline guarantee. [Search](strix/tools/web_search/tool.py) sends queries to Exa or Perplexity depending on selection and credentials. Exa may receive requested URLs, and Perplexity uses hosted inference for search. MCP programs and servers, remote Git and other intentional public traffic are separate trust decisions.

### Evidence

Local controller fixtures used Docker 29.4.0 and the hash-locked Python test image, with no build network and no application entrypoint. Docker warned about the two intentionally mandatory base arguments, which were supplied. The initial mode file was inaccessible to the non-root user. Moving it directly under `/etc` fixed both builds. Inspected labels matched the private and hosted file selections.

Each image passed 127 selected tests as UID 65532 with no external network, credentials or Docker socket. The [matrix](tests/test_inference_policy.py) exercises interactive and headless argument parsing, both overrides, omission, reset, two local marker services, SDK client binding, private route failures, redirects, proxies, base aliases and subscription denial. Mock preflight and resume parsing supplement it. Three third-party Pydantic warnings per selection. No model generation, actual sign-in, application launch, real TUI session or public provider call. The layer still defaults to the Phase 1 boundary check. Production controller packaging and live traffic observation remain unverified.

Rollback to `bd2fa8a0` removes these restrictions. Keep earlier builds disconnected.

## 3B Persistence

### Operator decisions

- Keep autosave, OAuth refresh, approval history, run state, reports and resumable staging. [Storage options](containers/boundary/STORAGE.md#private-settings-and-integration-inputs) add a private writable settings directory and an independent read-only MCP file. Both are opt-in. The dedicated controller constrains custom CLI settings to the active settings directory. The native CLI retains custom paths.
- [Settings](strix/config/loader.py) retain unrelated preferences and existing connection reset behavior. Unsetting a key may leave its saved value. Review the file to remove a saved credential. Environment overrides use case-insensitive names. When switching connection settings could carry saved custom headers, body options or secondary credentials to a different route, explicitly supply the named option again or select another configuration. Keep separate files for different providers. Edits made directly to an existing file cannot be compared against a previous configuration.
- [Secret storage](strix/utils/secret_files.py) rejects linked files and refuses to replace unreadable, malformed or non-object stores. Repair these privately. Duplicate environment names differing only in case also stop loading. New secret files use unique, neighboring owner-only temporary files, flushed before replacement. The [provider](strix/config/codex.py) takes an exclusive refresh lock on Linux. An unavailable lock stops refresh. Existing files stay in place until the next successful save. This provides no encryption, full crash recovery or general transaction across concurrent edits.
- [Request diagnostics](strix/llm/request_log.py) retain status, identifiers, usage and timings. They restrict response headers, filter sensitive structured fields and omit raw provider failure messages and bodies. Previously a diagnostic event could include cookies and custom authorization headers. The [run summary sink](strix/report/state.py#L1040) already selected a narrower set of fields. MCP validation warnings omit rejected input. Free-form errors elsewhere, custom metadata, controller subprocesses, transcripts, approval records and reports remain sensitive. Inspect exports separately.

### Verification

The [opt-in fixture](tests/test_controller_persistence.py) used four separate disposable containers under OrbStack, UID 65532, read-only roots, all capabilities dropped, no external network, no Docker socket and no operator credentials. Test code and Python sources were mounted read-only. The Compose configuration was rendered separately with an empty environment file and explicit dummy paths. Only the controller had the settings and MCP binds. The initializer had state and staging, and the daemon had staging and the project.

| Step | Observed result |
| --- | --- |
| Fresh | The real settings and credential writers saved distinct synthetic files. The settings directory had mode 0700. JSON and lock files had mode 0600 on the Mac. The MCP loader read the immutable file and skipped a malformed row without logging the dummy marker. |
| Replacement | Resume parsing restored the original project grant and instruction. A staged spec, approval record, report, synthetic snapshot and SQLite history survived. Private mode denied refresh. An explicit hosted selection permitted one simulated refresh for an expired record. |
| Second replacement | The private default returned. With explicit permission, the refreshed record was reusable without a second exchange. The old refresh marker was gone. No credential markers appeared in the test logs, report, controller state, project or staging. |
| Shared mounts only | A separate fixture could read the disposable project and staging. The controller state, settings and MCP paths were absent. This checks mount selection. It does not simulate a compromised privileged daemon. |

Repeated with fresh state after the final edits. Removed the two scratch volumes. Both local controller variants passed **574 selected tests each** against the same source, with seven deselections and six third-party Pydantic warnings per build. Exclusions covered viewer CLI help and terminal controller paths. Ruff lint and format checks passed for all 34 changed Python files across Phase 3.

No Strix process, real agent, model, OAuth exchange, MCP connection, privileged daemon or live resume was started for these Phase 3 checks. The simulated history exercises file survival and resume parsing only. A complete application run, extended real token rotation, host alias checks and containment of a compromised controller remain unverified.

Rollback to `67a07de7` removes the Phase 3B controls. Retain private files separately and reconcile the chosen settings location first. Removing an overlay can expose an older configuration to the controller again.
