# Why this fork exists

[Operator manual](docs/README.md) · [Disconnected quickstart](docs/quickstart.mdx) · [Review and known gaps](HARDENING-REVIEW.md)

I want to run Strix against projects I control, using a model I run myself. A scan can put source code, credentials and private findings in the same conversation. I want to know which services receive that information, what the agent can change on my machine and when a run is getting out of hand.

The goal is to keep the parts of Strix that make it useful while giving the operator more control over those decisions.

| Fork decision | Why |
| --- | --- |
| Remove product analytics, Strix Cloud accounts, email verification, report relay and automatic updates. Keep the local viewer and usage accounting. | Opening a report or starting a local session shouldn't require a vendor account or send an analytics event. |
| Default to private inference. Allow a hosted-provider build and an explicit per-launch override in either direction. | Operators should know where prompts go before the first request. A stored key or failed connection shouldn't silently change that choice. |
| Use a dedicated Docker daemon inside OrbStack, explicit workspace mounts and inspectable controller settings. Keep staged inputs in Docker volumes. | I want to edit a selected project and resume long runs without handing the controller my everyday Docker socket or entire home directory. |
| Make activity, resource limits and cleanup failures visible. | A local model can consume hours of compute while the displayed dollar cost stays at zero. I want to notice that early and be able to stop it. |
| Build locally, pin reviewed inputs and wait 14 days for routine updates. Review urgent security fixes manually. | The delay gives maintainers time to spot bad releases. The sandbox image contains a locally generated interception key, so the image and its cache stay local. |

The CLI, TUI, browser viewer, proxy, web search, remote Git, MCP and skills stay in scope. **Private inference does not make a run offline.** Search queries, repository requests and configured integrations can still send data elsewhere. Public internet access and the Mac host gateway are intentional. The controls reduce accidental access and unwanted communications. They cannot safely contain malware.

Read the [roadmap](HARDENING.md), [implementation plan](HARDENING-PLAN.md) and [Phase 0 baseline](HARDENING-BASELINE.md) for the decisions, current behavior and remaining checks.

> [!IMPORTANT]
> **With no arguments, the controller checks the boundary and exits.** It also accepts [local report, certificate and help commands](docs/README.md#local-controller-commands). It does not launch the autonomous engine. The [local build](docs/README.md#quickstart) supplies its own controller base. The sandbox still uses its separate local build and CA approval. The [verification record](HARDENING-REVIEW.md) covers disposable containers. Full application startup and connected traffic remain unverified.

---

## Strix Overview

This fork is based on [usestrix/strix](https://github.com/usestrix/strix). The examples below describe the self-hosted CLI. Upstream documentation and packages can differ from this checkout.

Strix is an autonomous security assessment tool. Its agents can execute code and make network requests. Use it only with authorization and review every reported finding.

**Key Capabilities:**

- **Full pentesting toolkit** - tools supplied by the separately built sandbox
- **Multi-agent orchestration** - teams of AI pentesters that collaborate and scale
- **Finding validation** - review supporting evidence and coverage before relying on results
- **Developer‑first CLI** - actionable findings with remediation guidance
- **Auto‑fix & reporting** - generate patches and compliance-ready pentest reports


<br>


<div align="center">
    <img src=".github/screenshot.png" alt="Strix Demo" width="1000" style="border-radius: 16px;">
</div>


## Use Cases

- **Application Security Testing** - Detect and validate critical vulnerabilities in your applications
- **Rapid Penetration Testing** - Get penetration tests done in hours, not weeks, with compliance reports
- **Bug Bounty Automation** - Automate bug bounty research and generate PoCs for faster reporting
- **Local reporting** - Review exit status, severity thresholds and saved findings. Hosted Actions are disabled for this fork.

## Local builds and updates

This fork has no public installer, automatic version check or self-update. Use a reviewed local build and provision the sandbox image in the selected daemon before use. The default `STRIX_IMAGE` is `strix-sandbox:dev`, matching the local build helper. Docker now requires a [local image and CA approval record](HARDENING-PHASE-4.md#4a-local-proxy-certificate). A tag can select an image, but only the approved full local ID can be used. Keep the image, its private key and cache local.

Build the controller, network image and wheel from a clean checkout with `docker buildx bake -f supply_chain/docker-bake.hcl` on a local Docker builder. The [quickstart](docs/quickstart.mdx) covers OrbStack and the disconnected check. Python and UI inputs are locked. The sandbox build remains separate and uses rolling downloads.

This fork removes Strix platform accounts, billing, source uploads, report email and feedback. [Local history](HARDENING-PHASE-2.md#2c-local-services) uses the viewer session. Model-provider authentication is separate.

## ✨ Features

### Agentic Pentesting Tools

Strix agents come equipped with a comprehensive offensive security toolkit - the same tools used by professional penetration testers and ethical hackers:

- **HTTP Interception Proxy** - Full request/response manipulation and analysis with Caido
- **Browser Exploitation** - Automated browser for testing XSS, CSRF, clickjacking, and auth bypass flows
- **Shell & Command Execution** - Interactive terminal for exploit development and post-exploitation
- **Custom Exploit Runtime** - Python sandbox for writing and validating proof-of-concept exploits
- **Reconnaissance & OSINT** - Automated attack surface mapping, subdomain enumeration, and fingerprinting
- **Static & Dynamic Code Analysis** - SAST + DAST capabilities for comprehensive application security testing
- **Vulnerability Knowledge Base** - Structured findings with CVSS scoring and OWASP classification

### Comprehensive Vulnerability Scanner

Strix identifies, validates, and exploits a wide range of security vulnerabilities across the OWASP Top 10 and beyond:

- **Broken Access Control** - IDOR, privilege escalation, auth bypass
- **Injection Attacks** - SQL injection, NoSQL injection, OS command injection, SSTI
- **Server-Side Vulnerabilities** - SSRF, XXE, insecure deserialization, RCE
- **Client-Side Attacks** - XSS (stored/reflected/DOM), prototype pollution, CSRF
- **Business Logic Flaws** - Race conditions, payment manipulation, workflow bypass
- **Authentication & Session** - JWT attacks, session fixation, credential stuffing vectors
- **Infrastructure & Cloud** - Misconfigurations, exposed services, cloud security issues
- **API Security** - Broken authentication, mass assignment, rate limiting bypass

### Graph of Agents (Multi-Agent Pentesting)

Advanced multi-agent orchestration for comprehensive automated penetration testing:

- **Distributed Pentesting** - Specialized AI agents for recon, exploitation, and post-exploitation
- **Scalable Security Testing** - Parallel execution across multiple targets for fast, comprehensive coverage
- **Dynamic Coordination** - Agents share discoveries, chain vulnerabilities, and collaborate like a red team

---

## 🖥️ Local Web Viewer

The native viewer reads saved run files. In the packaged controller, `view` checks the dedicated boundary first. Use the original state volume and reviewed viewer publication.

```bash
# Open the most recent run
strix view

# ...or open a specific run by name
strix view my-run-name
```

Keep the viewer URL and cookie private. A session can read all eligible runs in the same directory and may allow live steering and approvals. See the [viewer guide](docs/usage/viewer.mdx).

---

## Usage Examples

These are application syntax examples for an already provisioned environment. Running the CLI directly on the Mac can select the workstation engine. Dedicated mode uses explicit grants, read-only by default. Keep secrets out of command history.

### Basic Usage

```bash
# Scan a local codebase
strix --target ./app-directory

# Security review of a GitHub repository
strix --target https://github.com/org/repo

# Black-box web application assessment
strix --target https://your-app.com
```

### API Testing (OpenAPI / Swagger / Postman)

Point Strix at an API contract and it tests every declared endpoint instead of
having to discover them by crawling. Pair the spec with the live base URL so the
agent knows where to send traffic:

```bash
# OpenAPI / Swagger file, Postman export, or a live collection by id
strix --target ./openapi.yaml --target https://api.your-app.com
strix --target postman://<collection-uuid> --target https://api.your-app.com
```


### Advanced Testing Scenarios

```bash
# Multi-target testing (source code + deployed app)
strix -t https://github.com/org/app -t https://your-app.com

# Targets from a file, one target per non-empty, non-comment line
strix --target-list ./targets.txt
```

See the [CLI reference](docs/usage/cli.mdx) for every option, including scan modes, diff scope, instruction files, and budgets.

### Headless Mode

Headless mode reports status without the TUI. Check completion and severity thresholds in addition to the exit code. The budget tracks estimated spend. Missing prices can prevent a budget stop.

```bash
strix -n --target https://your-app.com
```

### Configuration

The standard controller requires an explicit private model endpoint and a compatible model name. Review the [inference rules and verification record](HARDENING-PHASE-3.md) before selecting a provider. The optional `--inference-mode private|hosted` flag overrides the controller build for a single invocation, including a resume. Hosted inference and provider login require hosted permission. The login command accepts the flag after `auth login`.

The CLI and TUI automatically save recognized settings, including keys and extra headers, in the controller's `~/.strix/cli-config.json` or the selected configuration file. A dedicated settings bind changes the default directory to `/var/lib/strix/settings`. This is sensitive plaintext. The launch permission is separate and is never saved as a preference. The [controller storage guide](containers/boundary/STORAGE.md#private-settings-and-integration-inputs) explains how to select a private settings directory and a separate read-only MCP file. Keep both outside project and export directories. Review [resource caps, input limits and budget warnings](HARDENING-PHASE-4.md#4b-runaway-protection) before choosing limits for a run.

#### Connect your own MCP servers

Treat MCP programs and skill inputs as trusted controller configuration. Review them before use.

Strix can connect to Model Context Protocol (MCP) servers you list and expose their tools to the agent during a run. Create `mcp-servers.json` in the active settings directory with a JSON list of local `stdio` servers or remote `http` servers:

```json
[
  {
    "name": "github",
    "transport": "http",
    "url": "https://api.githubcopilot.com/mcp/",
    "auth": { "kind": "bearer", "token": "your-token" },
    "allowed_tools": ["list_issues"]
  }
]
```

Each server's tools are namespaced by `name`, for example `github_list_issues`. See the [MCP documentation](docs/integrations/mcp.mdx) for the full schema, tool filtering, and `stdio` servers.

## Documentation

Use the [local documentation](docs/) and the [hardening plan](HARDENING-PLAN.md) for this fork.

## Contributing

See the [contributor guide](CONTRIBUTING.md) and [fork pull requests](https://github.com/asmnh/strix/pulls). Keep private findings and run data out of public issues.

## Acknowledgements

Strix builds on the incredible work of open-source projects like [LiteLLM](https://github.com/BerriAI/litellm), [Caido](https://github.com/caido/caido), [Nuclei](https://github.com/projectdiscovery/nuclei), [Playwright](https://github.com/microsoft/playwright), and [Bubble Tea](https://github.com/charmbracelet/bubbletea). Huge thanks to their maintainers!


> [!WARNING]
> **Authorized use only.** Strix actively tests the targets you point it at, so only run it against systems you own or have **explicit, written permission** to test, and stay within the agreed scope. Unauthorized testing is illegal in most jurisdictions.
> You alone are responsible for obtaining authorization and complying with the law. Strix is provided "as is" with no warranty or liability for misuse.
