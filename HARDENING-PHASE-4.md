# Phase 4 verification record

## 4A Local proxy certificate

### Operator contract

1. Assign an opaque local machine alias in `STRIX_CA_BUILDER` (1–64 letters, digits, dot, underscore or dash). The [build helper](scripts/docker.sh) passes this required build argument to the [sandbox image](containers/Dockerfile). Do not use a hardware ID, hostname or secret. No host identifiers are read automatically.
2. Keep the entire build local. The final layers generate the CA after downloads and installation, write its public marker at `/app/certs/ca.json`, and trust the CA inside the image. Never publish layers, images or caches or install this root on the Mac. The sandbox user can read the key and PKCS#12 bundle. An exposed image, cache or sandbox can compromise every session using that key.
3. Independently review the build, record the full image ID **on the selected daemon**, and compare the SHA-256 digest of the DER certificate with the marker and PKCS#12 public certificate. Use a stopped container to inspect public files. Copy the three marker fields, add the approved ID and save the following object privately as `sandbox-approval.json` in the [controller settings directory](containers/boundary/STORAGE.md#private-settings-and-integration-inputs). These placeholders are deliberately invalid.

```json
{
  "image_id": "sha256:<64 lowercase hex characters>",
  "ca_sha256": "<64 lowercase hex characters>",
  "created_utc": "YYYY-MM-DDTHH:MM:SSZ",
  "builder": "local-builder-alias"
}
```

4. [Preflight and Docker creation](strix/runtime/local_image.py) resolve a local selector, reject a missing or mismatched approval and use only the immutable ID for creation. Before startup the [Docker backend](strix/runtime/docker_client.py) reads bounded archives of the marker and public certificate, checks the marker, validity window and fingerprint, and attempts removal on rejection. No registry fallback. Keep the approval separate from CLI preferences. A marker documents the operator's choice. It cannot prove the image was never distributed, ensure the key remains secret or protect against an already compromised controller.
5. For rotation stop old sessions, use a fresh build without the cached CA layer, and supply the previous lowercase digest as `STRIX_PREVIOUS_CA`. A matching digest fails that build step. Check that the **new** fingerprint differs independently before updating approval. A plain rebuild can reuse a layer. Retire the old image and sensitive cache separately. Rollback to `7c2afce8` loses enforcement. Never restore a compromised key.

### Evidence and limits

Reviewed [PR 1154 at 2e489b7](https://github.com/usestrix/strix/pull/1154#issuecomment-5394051347). Kept the controller-facing listener and private port selection. Inner loopback alone would break a separate controller. [Fallback](strix/runtime/session_manager.py) still propagates the bootstrap failure to proxy consumers. CLI and TUI receive a warning distinguishing pass-through without capture from failure to start pass-through. Cancellation does not select fallback.

- Built only the exact CA generation and trust layers on a local Python base with build networking disabled. Two stopped containers from image `sha256:fc4ca6be383813f2b9d0824527e5289decdbdf2ea3022dab723b333de371959c` supplied their public archives to the [verification tests](tests/test_local_image.py). Both reported `aae4f2789e6b8fddb2ed03f2d5bdffb396494f4eb0886e598695a4a1fb04c655` for the public and PKCS#12 certificates. Both passed in-container trust checks. An uncached build with the previous fingerprint produced `040cc713e81dec82d00c0c6a529e1fd09fc5bac5e8bc809d127cccf9b776af53`.
- A non-root peer reached each neutral HTTP health page on port 48080 on an internal network without published ports. The fixtures and network were removed. Mac user, administrator and system trust setting hashes and system keychain sizes and modification times matched before and after. No push or external cache export ran.
- 104 selected offline checks passed, including archive and tag mismatches, mocked startup, [fallback](tests/test_caido_bootstrap.py), cancellation, grants and TUI components. No live Strix, Caido, intercept, real target or full Kali build. A working health fixture does not establish full SDK compatibility. Verify the actual local image and proxy separately before first use.

## 4B Runaway protection

### Controls and overrides

Use [the optional limits overlay](containers/boundary/compose.limits.yaml) with the controller. These settings are operator inputs. The [Docker client](strix/runtime/docker_client.py) passes configured caps to the inner Docker engine. Invalid settings now stop creation. Blank resource caps retain daemon defaults.

| Setting | Application and scope |
| --- | --- |
| `STRIX_SANDBOX_MEM_LIMIT`, `STRIX_SANDBOX_PIDS_LIMIT` | Positive memory size and process count. Memory, shared memory and storage accept bytes or binary k, m, g, t suffixes. |
| `STRIX_SANDBOX_CPUS`, `STRIX_SANDBOX_SHM_SIZE` | Positive CPU allocation, including fractions, and shared memory size. |
| `STRIX_SANDBOX_STORAGE_SIZE` | Optional writable-layer size. Requires support from the selected daemon and backing storage. No quota on host binds, controller history, volumes, engine cache or aggregate disk use. |
| `STRIX_SANDBOX_LOG_MAX_SIZE`, `STRIX_SANDBOX_LOG_MAX_FILE` | Keep existing Docker JSON log rotation at 50m × 3. Explicit `off` delegates to daemon defaults and can remove the bound. Controller logs are separate. |
| `STRIX_INPUT_MAX_BYTES` | 16 MiB per controller settings, instruction, target-list, MCP, skill or spec file and decoded Postman response. Streaming Postman reads reject redirects to avoid forwarding the key and following an unbounded body. Review a changed service endpoint separately. |
| `STRIX_WORKSPACE_MAX_BYTES` | 64 MiB total file content per workspace upload. Adjust on the controller for larger reviewed inputs. No limit on a mounted project tree. |

The file limits are conservative starting points, independent of the Docker settings. There is also a 10,000 target maximum and a YAML guard on expansion, depth and node count. These checks cover selected input paths. They cannot bound the entire parser heap, all network responses, helper caches or saved session history. Review unusually large files before raising a limit.

[Local notices](strix/runtime/limits.py) report the run and thresholds at 80% and 100% in the CLI and TUI. They sample configured memory, process and writable-layer usage every 30 seconds. Short peaks can pass between samples. If monitoring is unavailable, inspect the daemon. CPU and shared memory settings configure Docker only. The existing per-agent turn and shared spend controls retain their stop, pause and extension semantics. A zero or unavailable total can mean a free model or missing prices. The operator gets a warning with a configured dollar limit. A nominal price ceiling cannot guarantee termination with missing or partial cost data. In-flight requests can overshoot. Keep turn and container limits independent.

Cancellation requests and sandbox cleanup failures also go to the local status sink, log and the latest 32 notices in `limits.json` for the invocation. This file is separate from resumable state and is replaced on the next notice after resume. Treat pending cleanup as unconfirmed. Verify stranded containers directly on the selected daemon. No new scheduler or remote reporting.

### Evidence and limits

- Before choosing defaults, gzip compression and hashing under 128 MiB, 32 processes and half a CPU peaked at 4,333,568 bytes and six processes. An offline 113-test parser, settings, report and input workload under 1 GiB, 128 processes and one CPU peaked at 279,322,624 bytes and five processes. Neither represents concurrent browser work. Kept CPU, memory, process, shared memory and writable-layer limits opt-in pending representative measurements. Kept the existing 500-turn default.
- Rendered the overlay. OrbStack accepted and reported the explicit 64 MiB storage option and the memory, PID, CPU and log settings on a disposable container. This does not verify quota enforcement on the nested daemon. No disk filling or live exhaustion.
- 300 selected checks passed across 4A and 4B. [Synthetic checks](tests/test_operator_limits.py) cover invalid and disabled settings, sampled thresholds, an unpriced model, a small budget and extension, an interrupted idle child, failed deletion, readable run state and oversized inputs. [Existing policy checks](tests/test_budget_pause_policy.py) exercise hook behavior without starting agent loops. No full controller, TUI or live cancellation was exercised.
- Rollback to `cc9b555c` removes the limits overlay and new warnings. Preserve run directories. Existing containers retain their creation-time settings until replaced.
