"""Opt-in disposable, networkless container fixture. Never point at operator state."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import sys
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pytest

from strix.config import codex, inference, loader
from strix.core import storage
from strix.core.paths import run_dir_for, runtime_state_dir
from strix.interface import cli_args
from strix.interface.tui import approval_history
from strix.local_logging import setup_scan_logging
from strix.report.runs import list_run_summaries
from strix.report.writer import write_executive_report, write_run_record
from strix.tools.mcp.loader import load_user_mcp_configs


_STAGE = os.getenv("STRIX_TEST_PERSISTENCE")
_RUN = "persistence_fixture"
_MCP = Path("/etc/strix-mcp.json")
_MARKER = "marker-private-"
pytestmark = pytest.mark.skipif(
    _STAGE not in {"fresh", "rotate", "resume", "shared"},
    reason="requires disposable controller fixture mounts",
)


def _check_shared() -> None:
    assert (storage.PROJECT / "fixture").read_text().strip() == "fixture-project"
    assert os.statvfs(storage.PROJECT).f_flag & os.ST_RDONLY
    assert (storage.staging_dir("strix_api_specs", _RUN) / "fixture.json").read_text() == "{}"
    for root in (storage.STAGING, storage.PROJECT):
        _check_markers(root)


def _check_markers(root: Path) -> None:
    for file in root.rglob("*"):
        if file.is_file():
            assert _MARKER.encode() not in file.read_bytes(), file


def _seed(run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert not list(storage.SETTINGS.iterdir())
    assert not list(storage.STAGING.iterdir())
    for name, value in {
        "STRIX_LLM": "fixture",
        "LLM_API_KEY": _MARKER + "llm",
        "LLM_EXTRA_HEADERS": json.dumps({"X-Custom": _MARKER + "header"}),
        "EXA_API_KEY": _MARKER + "search",
    }.items():
        monkeypatch.setenv(name, value)
    loader.persist_current()
    codex.save_record(
        {
            "type": "oauth",
            "access": _MARKER + "old",
            "refresh": _MARKER + "prior",
            "expires_at": 0,
            "account_id": "fixture",
        }
    )
    staged = storage.staging_dir("strix_api_specs", _RUN)
    staged.mkdir(parents=True)
    (staged / "fixture.json").write_text("{}")
    write_run_record(
        run,
        {
            "run_name": _RUN,
            "instruction": "fixture",
            "status": "interrupted",
            "workspace_mount": str(storage.PROJECT),
            "storage_grants": storage.grants(),
            "scan_mode": "deep",
            "targets_info": [],
            "local_sources": [],
        },
    )
    state = runtime_state_dir(run)
    state.mkdir()
    (state / "agents.json").write_text("{}")
    with closing(sqlite3.connect(state / "agents.db")) as db:
        db.execute("CREATE TABLE fixture (value TEXT)")
        db.execute("INSERT INTO fixture VALUES ('history')")
        db.commit()
    approval_history.record_approval_history(run, "fixture", "history")
    write_executive_report(run, "fixture report")


def _check_resume(run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["strix", "--resume", _RUN])
    args = cli_args.parse_arguments()
    assert args.inference_mode is None
    assert args.instruction == "fixture"
    assert args.workspace_mount == str(storage.PROJECT)
    assert list_run_summaries()[0].resumable
    assert approval_history.read_approval_history(run)[0]["content"] == "history"
    with closing(sqlite3.connect(runtime_state_dir(run) / "agents.db")) as db:
        assert db.execute("SELECT value FROM fixture").fetchone() == ("history",)
    assert "fixture report" in (run / "penetration_test_report.md").read_text()
    with pytest.raises(inference.InferenceError):
        codex.get_valid_token()
    inference.select_mode(["hosted"])
    refresh = Mock(
        return_value={
            "type": "oauth",
            "access": _MARKER + "new",
            "refresh": _MARKER + "rotated",
            "expires_at": time.time() + 7200,
            "account_id": "fixture",
        }
    )
    monkeypatch.setattr(codex, "refresh_tokens", refresh)
    assert codex.get_valid_token() == (_MARKER + "new", "fixture")
    assert codex.get_valid_token() == (_MARKER + "new", "fixture")
    if _STAGE == "rotate":
        refresh.assert_called_once_with(_MARKER + "prior")
    else:
        refresh.assert_not_called()
    assert _MARKER + "prior" not in codex.AUTH_PATH.read_text()
    assert _MARKER + "rotated" in codex.AUTH_PATH.read_text()
    loader.persist_current()


def test_container_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    assert os.getenv("STRIX_DIND_PROJECT") == "persistence-fixture"
    assert os.getuid() == 65532
    if _STAGE == "shared":
        for path in (storage.STATE, storage.SETTINGS, _MCP):
            assert not path.exists()
        _check_shared()
        return
    assert Path.home() == storage.STATE
    assert storage.settings_dir() == storage.SETTINGS
    assert os.statvfs(_MCP).f_flag & os.ST_RDONLY
    assert _MARKER + "mcp" in _MCP.read_text()
    monkeypatch.setenv("STRIX_MCP_CONFIG", str(_MCP))
    monkeypatch.setattr(approval_history, "HISTORY_DIR", Path.home() / ".strix/approval-history")
    run = run_dir_for(_RUN)
    if _STAGE == "fresh":
        assert not run.exists()
        storage.STATE.chmod(0o700)
        storage.STAGING.chmod(0o700)
    else:
        assert run.is_dir()
    teardown = setup_scan_logging(run)
    try:
        inference.select_mode(None)
        assert inference.private()
        if _STAGE == "fresh":
            _seed(run, monkeypatch)
        else:
            _check_resume(run, monkeypatch)
        assert [c.name for c in load_user_mcp_configs()] == ["fixture"]
        settings = loader.load_settings()
        assert settings.llm.api_key == _MARKER + "llm"
        assert settings.llm.extra_headers == {"X-Custom": _MARKER + "header"}
        assert settings.integrations.exa_api_key == _MARKER + "search"
    finally:
        teardown()
    assert "Skipping invalid MCP" in (run / "strix.log").read_text()
    assert "hosted" not in loader._DEFAULT_PATH.read_text()
    assert "oauth" not in loader._DEFAULT_PATH.read_text()
    assert "EXA_API_KEY" not in codex.AUTH_PATH.read_text()
    for path in (loader._DEFAULT_PATH, codex.AUTH_PATH):
        assert path.parent == storage.SETTINGS
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        storage.mount_source(storage.SETTINGS, "settings", _RUN)
    _check_markers(storage.STATE)
    _check_shared()
