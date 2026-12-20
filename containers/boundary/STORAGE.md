# Phase 1B — Explicit mounts and durable sessions

**Status — disconnected storage rehearsal passed.** The controller entry point remains the [Phase 1A check](README.md). Nothing here launches Strix. The CLI, TUI and viewer changes have had static checks only. The application still needs an end-to-end resume check before use with real data.

## Selecting the layout

Use a unique Compose project name per workspace and the reviewed local images described in [the base configuration](README.md#local-input-contract). Keep Compose files and environment settings outside the target tree. Load [compose.yaml](compose.yaml) first, then [compose.storage.yaml](compose.storage.yaml). Add only the optional files needed for that project. Inspect the resolved configuration before starting services. Use an explicit trusted environment file or an empty one to avoid using a project's own `.env`.

| Selection | What becomes accessible | What persists |
| --- | --- | --- |
| Storage overlay | Controller home at `/var/lib/strix/state`. The daemon has no direct mount of this volume. | Configuration, credentials written under home, run records, history, reports and logs under `strix_runs`. |
| Storage overlay | Controller and daemon share `/var/lib/strix/staging` at the same path. An inner workload gets only selected per-run subdirectories. | Editable repository trees under `strix_repos/<run>` and read-only spec inputs under `strix_api_specs/<run>`. |
| [Project overlay](compose.project.yaml) | Set `STRIX_PROJECT_DIR` to an existing absolute host directory. Both outer services see it at `/work/project`, the controller's working directory. Read-only by default. | Set `STRIX_PROJECT_READ_ONLY=false` only for intentional host edits. Writes and deletions affect the original directory immediately. |
| [Reference overlay](compose.references.yaml) | Set `STRIX_REFERENCE_DIR` to an existing absolute host directory. Only the controller mounts `/work/references`, read-only. | Selected input files can be copied into sessions. Copies and their contents may persist in run history. The original bind stays read-only. |
| Base volumes | Socket directory shared with the controller and engine storage mounted by DinD. | Separate from history. Losing the engine can lose unsaved work in container layers. |

The storage initializer runs once per startup as root with only CHOWN and FOWNER, no network, socket or host binds. It sets ownership of the two named volume roots to 65532 and mode 0700 without traversing contents. These are persistent, unencrypted files. Keep them private and back them up together. Check the real project's UID and filesystem permissions before granting writes. The initializer never fixes host ownership.

Without the project overlay the working directory is private state. A request to share that directory fails. There is no automatic bind of the launch directory. Only grant dedicated trees. A read-only directory can still expose credentials, ignored files or links. Never automatically open or execute generated outputs on the workstation.

## What changed in the code

- [Run paths](../../strix/core/paths.py) now use the private volume in dedicated mode, independently of the working directory. [History](../../strix/report/runs.py), CLI, picker and viewer use the same location. Native installations keep their working-directory layout.
- [Input selection](../../strix/interface/utils.py) checks explicit file and directory grants. Fresh clones and staged API specs use durable locations and refuse to replace existing data. The [setup code](../../strix/interface/scan_setup.py) records fingerprints of selected host paths. Raw host paths remain visible to the controller and to anyone inspecting its environment.
- [Resume](../../strix/interface/cli_args.py#L495) checks current bindings through [storage.py](../../strix/core/storage.py) before reusing local sources, working directories and extra files. A missing grant, a changed source path or a missing staged input stops restoration. Restore the original bind or explicitly supply replacement extra files. Staged specs are remounted once, even when the original spec input is gone.
- The [bind builder](../../strix/runtime/mounts.py) checks sources against the project or the current run again and enforces read-only grants. The [session manager](../../strix/runtime/session_manager.py#L308) supplies the run ID. The controller rejects an alternate backend in dedicated mode. Read-only projects are identified as such in the task description.

**Limits.** The fingerprints detect changed path strings. They cannot detect a directory replaced at the same host path or authenticate a modified record. Use canonical host paths, avoid concurrent changes to directory links and dedicate a Compose project to each workspace. Path checks are not atomic with later opens or Docker mounts. The controller controls the privileged nested daemon. Direct mount separation does not isolate a compromised daemon from the OrbStack Linux environment. This pass does not filter network traffic or prevent project-specific code from affecting controller-side tools.

## Verification record

Used the same local arm64 OrbStack and Docker inputs as [Phase 1A](README.md#verification-record--phase-1a), extending the cached fixture with the storage, path and bind modules. The nested image was a cached stock Python image loaded over the private Docker socket. No real credentials, targets, application processes or network downloads were needed for the rehearsal.

| Check | Result |
| --- | --- |
| Unit checks | [21 storage cases](../../tests/test_boundary_storage.py) and 24 endpoint cases passed offline. Three CLI or full-backend cases were excluded. Ruff lint and formatting passed on all 15 changed Python files. |
| Effective mounts | Daemon inspection showed engine data, socket, staging and the selected project. Neither private state nor references appeared. The controller checked UID, both volume modes, home and working directory. |
| Read-only case | Writing the project or references from the controller returned a read-only filesystem error. The real bind builder and Docker SDK mounted the project, spec and a synthetic repository in a non-root nested fixture. Project and spec writes failed. Repository edits succeeded. No private state, references or Docker socket were present at the controller paths inside it. |
| Container replacement | Removed both outer services while keeping the volumes. Recreated with explicit project writes. A mock config file, SQLite row, run record, clone edit and staged spec survived. The nested fixture wrote the expected file to the disposable host directory. The reference and staged spec stayed read-only. |
| Grant removal and teardown | Recreated with no host binds. The saved workspace was rejected and history remained readable. The boundary check still passed. Removed the test services and all four scratch volumes and verified no matching containers or volumes remained. |

A synthetic directory stood in for a cloned repository. Actual Git acquisition, full SDK session creation, authentication refresh, interrupted application resume, the viewer and interactive prompts remain unverified. A saved transcript does not restore processes, sockets or unsaved memory.

## Retention and rollback

Stopping or replacing containers with the same project and named volumes preserves durable state. The controller's temporary files disappear when it is replaced. Ordinary teardown without volume removal retains the named volumes. Explicit volume removal destroys their contents, including saved work and credentials. It does not undo host edits. Export reviewed files separately if needed.

To roll back, stop this project's services, retain the volumes, and select the Phase 1A tree at `175be006` with its base manifest and corresponding local images. Do not mount the state volume as a project or silently migrate history into a source tree.
