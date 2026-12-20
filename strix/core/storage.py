"""Path grants for the dedicated Docker controller. No grants come from run records."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any


STATE = Path("/var/lib/strix/state")
STAGING = Path("/var/lib/strix/staging")
SETTINGS = Path("/var/lib/strix/settings")
PROJECT = Path("/work/project")
REFERENCES = Path("/work/references")


def dedicated() -> bool:
    return (
        "STRIX_DIND_PROJECT" in os.environ
        or "STRIX_NETWORK_POLICY" in os.environ
        or os.environ.get("DOCKER_HOST", "").strip() == "unix:///run/strix-dind/docker.sock"
    )


def settings_dir() -> Path:
    """Only controller state or a dedicated private directory may hold credentials."""
    if not dedicated():
        return Path.home() / ".strix"
    root = STATE / ".strix"
    if "STRIX_SETTINGS_DIR" in os.environ:
        root = SETTINGS
        if not root.is_dir() or root.stat().st_mode & 0o777 != 0o700:
            raise ValueError("Select an existing private controller settings mount with mode 0700")
    for secret in ("STRIX_SETTINGS_DIR", "STRIX_MCP_FILE"):
        if secret not in os.environ:
            continue
        # Conservative for case-insensitive macOS host paths. Still check aliases on the host.
        source = Path(os.environ[secret].casefold())
        if not source.is_absolute() or ".." in source.parts or source == Path("/"):
            raise ValueError(f"{secret} must be a dedicated absolute path")
        for grant in ("STRIX_PROJECT_DIR", "STRIX_REFERENCE_DIR"):
            if grant in os.environ:
                shared = Path(os.environ[grant].casefold())
                if (
                    ".." in shared.parts
                    or not shared.is_absolute()
                    or source.is_relative_to(shared)
                    or shared.is_relative_to(source)
                ):
                    raise ValueError(f"Keep {secret} separate from {grant}")
    if root.resolve() != root:
        raise ValueError("Controller settings directory must not use links")
    return root


def config_file(path: Path) -> Path:
    if dedicated() and (
        path.parent != settings_dir()
        or path.resolve() != path
        or path.name.casefold()
        in {"subscription-auth.json", "mcp-servers.json", "sandbox-approval.json"}
        or path.suffix != ".json"
    ):
        raise ValueError("Use a separate JSON file in the controller settings directory")
    return path


def component(value: str) -> str:
    if not value or value in {".", ".."} or "/" in value or "\\" in value or "\0" in value:
        raise ValueError(f"Expected a single path component, got {value!r}")
    return value


def _mapping(root: Path) -> str:
    key = "STRIX_PROJECT_DIR" if root == PROJECT else "STRIX_REFERENCE_DIR"
    source = os.environ.get(key, "")
    if not Path(source).is_absolute():
        raise ValueError(f"{key} must select an absolute host directory")
    return hashlib.sha256(source.encode()).hexdigest()


def grants() -> dict[str, str]:
    """Detect accidental remaps. The live mounts remain the authority."""
    return {
        str(root): _mapping(root)
        for root, key in ((PROJECT, "STRIX_PROJECT_DIR"), (REFERENCES, "STRIX_REFERENCE_DIR"))
        if key in os.environ
    }


def project_read_only() -> bool:
    _mapping(PROJECT)
    mode = os.environ.get("STRIX_PROJECT_READ_ONLY", "").lower()
    if mode not in {"true", "false"}:
        raise ValueError("No project grant. Select a project and its read-only mode.")
    return mode == "true"


def _under(path: Path, root: Path) -> bool:
    return path.is_relative_to(root) and path.resolve().is_relative_to(root)


def project_dir(path: Path) -> Path:
    """The same canonical path must refer to the granted tree in both containers."""
    project_read_only()
    if not _under(path.absolute(), PROJECT) or not path.is_dir():
        raise ValueError(f"Directory is outside the current project grant or missing: {path}")
    return path.resolve()


def input_file(path: Path) -> Path:
    """Only operator-selected project or reference files may be copied into a session."""
    if not dedicated():
        return path
    absolute = path.absolute()
    if _under(absolute, PROJECT):
        project_read_only()
    elif _under(absolute, REFERENCES):
        _mapping(REFERENCES)
    else:
        raise ValueError(f"File is outside the current input grants: {path}")
    if not path.is_file():
        raise ValueError(f"Granted input is missing: {path}")
    return path.resolve()


def staging_dir(category: str, run: str) -> Path:
    if not dedicated():
        return Path(tempfile.gettempdir()) / category / run
    path = STAGING / component(category) / component(run)
    if path.resolve() != path:
        raise ValueError(f"Staging path must not use links: {path}")
    return path


def mount_source(path: Path, subdir: str, run: str) -> tuple[Path, bool]:
    """Check a live or restored source immediately before constructing its bind."""
    component(subdir)
    if _under(path.absolute(), PROJECT):
        return project_dir(path), project_read_only()
    specs = staging_dir("strix_api_specs", run)
    clone = staging_dir("strix_repos", run) / subdir
    allowed = path == clone or (path == specs and subdir == "api-specs")
    if allowed and path.resolve() == path and path.is_dir():
        return path, path == specs
    raise ValueError(f"Source is outside the current project and run grants: {path}")


def spec_source(staged: Path) -> dict[str, Any]:
    return {
        "source_path": str(staged),
        "workspace_subdir": "api-specs",
        "protect_metadata": False,
        "read_only": True,
    }


def _check_mapping(state: dict[str, Any], path: Path, *, file: bool = False) -> None:
    resolved = input_file(path) if file else project_dir(path)
    if path != resolved:
        raise ValueError(f"Saved path is no longer canonical: {path}")
    root = PROJECT if path.is_relative_to(PROJECT) else REFERENCES
    if state.get("storage_grants", {}).get(str(root)) != _mapping(root):
        raise ValueError(f"Missing or changed mapping for {root}. Restore the original bind.")


def check_resume(state: dict[str, Any], run: str, *, restore_files: bool) -> list[dict[str, Any]]:
    """Reject stale sources before preparing diffs, sending files or requesting Docker binds."""
    component(run)
    sources = []
    if workspace := state.get("workspace_mount"):
        _check_mapping(state, Path(workspace))
    for target in state.get("targets_info") or []:
        details = target["details"]
        if target["type"] == "local_code":
            _check_mapping(state, Path(details["target_path"]))
            component(details["workspace_subdir"])
        elif target["type"] == "repository":
            name = component(details["workspace_subdir"])
            clone = Path(details["cloned_repo_path"])
            if clone != staging_dir("strix_repos", run) / name:
                raise ValueError("Saved repository does not belong to this run")
            mount_source(clone, name, run)
        elif target["type"] == "api_spec":
            staged = staging_dir("strix_api_specs", run)
            workspace_file = Path(details["workspace_path"])
            if workspace_file.parent != Path("/workspace/api-specs"):
                raise ValueError("Invalid saved specification destination")
            spec = staged / component(workspace_file.name)
            if not spec.is_file() or spec.is_symlink():
                raise ValueError(f"Staged specification is missing or linked: {spec}")
            if not sources:
                sources.append(spec_source(staged))
    if restore_files:
        for item in state.get("workspace_files") or []:
            _check_mapping(state, Path(item["source_path"]), file=True)
    return sources
