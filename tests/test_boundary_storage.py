"""Only synthetic local directories and standard-library storage helpers."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from strix.core import network, storage
from strix.core.paths import latest_run_dir, run_dir_for, runs_base_dir
from strix.interface import cli_args, utils
from strix.runtime.mounts import build_bind_mounts


@pytest.fixture(autouse=True)
def controller(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("PROJECT", "REFERENCES", "STATE", "STAGING"):
        path = tmp_path.resolve() / name
        path.mkdir()
        monkeypatch.setattr(storage, name, path)
    monkeypatch.setenv("STRIX_DIND_PROJECT", "fixture")
    monkeypatch.setenv("STRIX_PROJECT_DIR", "/host/one")
    monkeypatch.setenv("STRIX_PROJECT_READ_ONLY", "true")
    monkeypatch.setenv("STRIX_REFERENCE_DIR", "/host/docs")
    monkeypatch.chdir(storage.PROJECT)


def test_native_paths_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRIX_DIND_PROJECT")
    monkeypatch.delenv("DOCKER_HOST", raising=False)
    assert run_dir_for("demo") == storage.PROJECT / "strix_runs/demo"
    assert storage.input_file(Path("relative")) == Path("relative")
    assert storage.STAGING not in storage.staging_dir("strix_repos", "demo").parents
    assert not build_bind_mounts([{"source_path": ".", "workspace_subdir": "demo"}])[0]["read_only"]


def test_socket_alone_never_selects_native_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRIX_DIND_PROJECT")
    monkeypatch.setenv("DOCKER_HOST", "unix:///run/strix-dind/docker.sock")
    assert runs_base_dir().parent == storage.STATE


def test_changed_local_target_is_rejected() -> None:
    tree = storage.PROJECT / "tree"
    tree.mkdir()
    details = {"target_path": str(tree), "workspace_subdir": "tree"}
    state = {
        "storage_grants": storage.grants(),
        "targets_info": [{"type": "local_code", "details": details}],
    }
    assert storage.check_resume(state, "demo", restore_files=True) == []
    tree.rmdir()
    tree.symlink_to(storage.PROJECT)
    with pytest.raises(ValueError):
        storage.check_resume(state, "demo", restore_files=True)


def test_private_history(monkeypatch: pytest.MonkeyPatch) -> None:
    run = run_dir_for("demo")
    run.mkdir(parents=True)
    (run / "run.json").write_text("{}")
    monkeypatch.chdir(storage.REFERENCES)
    assert latest_run_dir() == run == storage.STATE / "strix_runs/demo"
    assert runs_base_dir(cwd=storage.PROJECT) == run.parent
    (runs_base_dir() / "linked").symlink_to(run)
    with pytest.raises(ValueError):
        run_dir_for("linked")
    (run / ".state").symlink_to(storage.PROJECT)
    assert latest_run_dir() is None


@pytest.mark.parametrize("name", ["", ".", "..", "../one", "/file", "one/two", r"a\b", "a\0b"])
def test_single_component(name: str) -> None:
    with pytest.raises(ValueError):
        run_dir_for(name)
    with pytest.raises(ValueError):
        storage.staging_dir("strix_repos", name)
    with pytest.raises(ValueError):
        storage.mount_source(storage.PROJECT, name, "demo")


@pytest.mark.parametrize("mode", ["", "yes", "0"])
def test_ambiguous_permissions_fail(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setenv("STRIX_PROJECT_READ_ONLY", mode)
    with pytest.raises(ValueError):
        storage.project_dir(Path.cwd())


def test_workspace_requires_live_grant(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {"workspace_mount": str(Path.cwd()), "storage_grants": storage.grants()}
    assert storage.check_resume(state, "demo", restore_files=True) == []
    monkeypatch.delenv("STRIX_PROJECT_DIR")
    with pytest.raises(ValueError):
        storage.check_resume(state, "demo", restore_files=True)
    for changed in ("relative", "/host/two"):
        monkeypatch.setenv("STRIX_PROJECT_DIR", changed)
        with pytest.raises(ValueError):
            storage.check_resume(state, "demo", restore_files=True)


def test_bind_permissions(monkeypatch: pytest.MonkeyPatch) -> None:
    (storage.PROJECT / ".git").mkdir()
    source = {"source_path": ".", "workspace_subdir": "tree", "protect_metadata": True}
    assert build_bind_mounts([source])[0]["read_only"]
    monkeypatch.setenv("STRIX_PROJECT_READ_ONLY", "false")
    project, metadata = build_bind_mounts([source])
    assert not project["read_only"]
    assert metadata["target"] == "/workspace/tree/.git"
    assert metadata["read_only"]
    assert build_bind_mounts([{**source, "read_only": True}])[0]["read_only"]
    with pytest.raises(ValueError):
        build_bind_mounts([source, source])


def test_private_and_linked_inputs_denied() -> None:
    private = storage.STATE / "config"
    private.touch()
    link = storage.PROJECT / "linked"
    link.symlink_to(storage.STATE)
    for path in (private, link / "config", storage.PROJECT / "../STATE/config"):
        with pytest.raises(ValueError):
            storage.input_file(path)
    for root in (link, storage.STATE, storage.REFERENCES, storage.STAGING):
        with pytest.raises(ValueError):
            build_bind_mounts(
                [{"source_path": str(root), "workspace_subdir": "tree"}], run_name="x"
            )
    with pytest.raises(ValueError):
        storage.check_resume({"workspace_mount": str(link)}, "x", restore_files=True)


def test_reference_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    ref = storage.REFERENCES / "note"
    ref.touch()
    state = {"workspace_files": [{"source_path": str(ref)}], "storage_grants": storage.grants()}
    assert storage.check_resume(state, "x", restore_files=True) == []
    monkeypatch.setenv("STRIX_REFERENCE_DIR", "/host/other")
    with pytest.raises(ValueError):
        storage.check_resume(state, "x", restore_files=True)
    ref.unlink()
    with pytest.raises(ValueError):
        storage.check_resume(state, "x", restore_files=True)
    assert storage.check_resume(state, "x", restore_files=False) == []


def test_staged_repository_is_run_specific() -> None:
    clone = storage.staging_dir("strix_repos", "one") / "tree"
    clone.mkdir(parents=True)
    details = {"workspace_subdir": "tree", "cloned_repo_path": str(clone)}
    state = {"targets_info": [{"type": "repository", "details": details}]}
    assert storage.check_resume(state, "one", restore_files=True) == []
    assert storage.mount_source(clone, "tree", "one") == (clone, False)
    with pytest.raises(ValueError):
        storage.check_resume(state, "two", restore_files=True)
    clone.rmdir()
    clone.symlink_to(storage.STATE)
    with pytest.raises(ValueError):
        storage.check_resume(state, "one", restore_files=True)


def test_settings_are_controller_only(monkeypatch: pytest.MonkeyPatch) -> None:
    assert storage.settings_dir() == storage.STATE / ".strix"
    private = storage.STATE.parent / "private"
    private.mkdir(mode=0o700)
    monkeypatch.setattr(storage, "SETTINGS", private)
    monkeypatch.setenv("STRIX_SETTINGS_DIR", "/host/private")
    private.chmod(0o755)
    with pytest.raises(ValueError):
        storage.settings_dir()
    private.chmod(0o700)
    assert storage.config_file(private / "custom.json") == private / "custom.json"
    for path in (
        storage.PROJECT / "custom.json",
        storage.STAGING / "copy.json",
        private / "subscription-auth.json",
        private / "mcp-servers.json",
    ):
        with pytest.raises(ValueError):
            storage.config_file(path)
    (private / "link.json").symlink_to(storage.PROJECT / "bad.json")
    with pytest.raises(ValueError):
        storage.config_file(private / "link.json")
    with pytest.raises(ValueError):
        storage.mount_source(private, "source", "demo")
    monkeypatch.setenv("STRIX_MCP_FILE", "/host/docs/config.json")
    with pytest.raises(ValueError):
        storage.settings_dir()
    monkeypatch.delenv("STRIX_MCP_FILE")
    for path_str in (
        "/host/one",
        "/Host/One/config",
        "/host/one/settings",
        "/host",
        "relative",
        "/host/one/../two",
    ):
        monkeypatch.setenv("STRIX_SETTINGS_DIR", path_str)
        with pytest.raises(ValueError):
            storage.settings_dir()


def test_specs_restored_once_and_read_only() -> None:
    staged = storage.staging_dir("strix_api_specs", "one")
    staged.mkdir(parents=True)
    targets = []
    for name in ("a.json", "b.json"):
        (staged / name).touch()
        details = {"workspace_path": f"/workspace/api-specs/{name}"}
        targets.append({"type": "api_spec", "details": details})
    state = {"targets_info": targets}
    sources = storage.check_resume(state, "one", restore_files=True)
    assert len(sources) == 1
    sources[0]["read_only"] = False
    assert build_bind_mounts(sources, run_name="one")[0]["read_only"]
    with pytest.raises(ValueError):
        build_bind_mounts(sources, run_name="two")
    (staged / "a.json").unlink()
    with pytest.raises(ValueError):
        storage.check_resume(state, "one", restore_files=True)


def test_resume_cannot_add_host_or_network_grants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_NETWORK_POLICY", "1")
    monkeypatch.setenv("STRIX_SANDBOX_TCP", "")
    monkeypatch.setenv("STRIX_CONTROLLER_TCP", "10.0.0.1:8080")
    monkeypatch.setenv("STRIX_DOCKER_SANDBOX_NETWORK", "bridge")
    monkeypatch.setattr(sys, "argv", ["strix", "--resume", "demo"])
    run = run_dir_for("demo")
    (run / ".state").mkdir(parents=True)
    (run / ".state/agents.json").write_text("{}")
    saved = {
        "run_name": "demo",
        "workspace_mount": str(storage.PROJECT),
        "storage_grants": storage.grants(),
        "instruction": "fixture",
        "targets_info": [],
        "local_sources": [{"source_path": str(storage.STATE), "workspace_subdir": "private"}],
        "read_only": False,
        "network": "host",
        "inference_mode": "hosted",
        "env": {
            "STRIX_CONTROLLER_TCP": "10.0.0.2:9090",
            "STRIX_SANDBOX_TCP": "10.0.0.2:9090",
            "STRIX_DOCKER_SANDBOX_NETWORK": "host",
            "STRIX_PROJECT_READ_ONLY": "false",
        },
    }
    (run / "run.json").write_text(json.dumps(saved))
    args = cli_args.parse_arguments()
    mounts = build_bind_mounts(args.local_sources, run_name="demo")
    assert len(mounts) == 1
    assert mounts[0]["source"] == str(storage.PROJECT)
    assert mounts[0]["read_only"]
    assert args.inference_mode is None
    assert os.environ["STRIX_SANDBOX_TCP"] == ""
    assert os.environ["STRIX_CONTROLLER_TCP"] == "10.0.0.1:8080"
    assert network.sandbox_network(os.environ["STRIX_DOCKER_SANDBOX_NETWORK"]) is None
    saved["workspace_mount"] = str(storage.STATE)
    (run / "run.json").write_text(json.dumps(saved))
    with pytest.raises(SystemExit):
        cli_args.parse_arguments()


@pytest.mark.parametrize(
    "url", ["https://example.invalid/repo.git", "git@example.invalid:project/repo.git"]
)
def test_git_staging_and_resume_contract(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    run = Mock()
    monkeypatch.setattr(utils.shutil, "which", lambda _name: "/fixture/git")
    monkeypatch.setattr(utils.subprocess, "run", run)
    kind, details = utils.infer_target_type(url)
    assert kind == "repository"
    path = Path(utils.clone_repository(details["target_repo"], "demo", "source"))
    assert path == storage.STAGING / "strix_repos/demo/source"
    run.assert_called_once_with(
        ["/fixture/git", "clone", url, str(path)], capture_output=True, text=True, check=True
    )
    path.mkdir()
    details.update({"workspace_subdir": "source", "cloned_repo_path": str(path)})
    targets = [{"type": kind, "details": details}]
    storage.check_resume({"targets_info": targets}, "demo", restore_files=False)
    mounts = build_bind_mounts(utils.collect_local_sources(targets), run_name="demo")
    assert mounts == [{"source": str(path), "target": "/workspace/source", "read_only": False}]
    with pytest.raises(ValueError, match="existing clone"):
        utils.clone_repository(url, "demo", "source")
    run.assert_called_once()
