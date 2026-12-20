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
