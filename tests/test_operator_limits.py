"""Only dummy ledgers, SDK doubles, files and idle tasks. No application startup."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, Mock

import pytest
import yaml

from strix.core.agents import AgentCoordinator, AgentRuntime
from strix.core.hooks import BudgetExceededError, ReportUsageHooks
from strix.interface import utils
from strix.interface.tui.runtime import GoTuiRuntime
from strix.runtime import session_manager
from strix.runtime.docker_client import _apply_log_limits
from strix.runtime.limits import LimitNotices, docker_limits
from strix.utils.api_spec import SpecParseError, _read_postman_response, load_spec
from strix.utils.input_limits import limited_yaml


if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def clear_options(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "MEM_LIMIT",
        "CPUS",
        "PIDS_LIMIT",
        "SHM_SIZE",
        "STORAGE_SIZE",
        "LOG_MAX_SIZE",
        "LOG_MAX_FILE",
    ):
        monkeypatch.delenv(f"STRIX_SANDBOX_{key}", raising=False)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CPUS", "nan"),
        ("CPUS", "bad"),
        ("PIDS_LIMIT", "-1"),
        ("MEM_LIMIT", "0"),
        ("SHM_SIZE", "2gbad"),
        ("STORAGE_SIZE", "-1g"),
        ("LOG_MAX_SIZE", "abc"),
        ("LOG_MAX_FILE", "-1"),
    ],
)
def test_reject_invalid_limits(name: str, value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(f"STRIX_SANDBOX_{name}", value)
    with pytest.raises(ValueError, match=name):
        _apply_log_limits(docker_limits())


def test_settings_and_log_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    opts = docker_limits()
    assert not opts
    _apply_log_limits(opts)
    assert opts["log_config"]["Config"] == {"max-size": "50m", "max-file": "3"}
    monkeypatch.setenv("STRIX_SANDBOX_CPUS", "0.5")
    monkeypatch.setenv("STRIX_SANDBOX_PIDS_LIMIT", "48")
    monkeypatch.setenv("STRIX_SANDBOX_MEM_LIMIT", "256m")
    monkeypatch.setenv("STRIX_SANDBOX_STORAGE_SIZE", "2g")
    assert docker_limits() == {
        "nano_cpus": 500000000,
        "pids_limit": 48,
        "mem_limit": 256 * 1024**2,
        "storage_opt": {"size": str(2 * 1024**3)},
    }
    monkeypatch.setenv("STRIX_SANDBOX_LOG_MAX_SIZE", "off")
    kwargs: dict[str, Any] = {}
    _apply_log_limits(kwargs)
    assert not kwargs


@pytest.mark.asyncio
async def test_resource_samples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("MEM_LIMIT", "PIDS_LIMIT", "STORAGE_SIZE"):
        monkeypatch.setenv(f"STRIX_SANDBOX_{key}", "100")
    client = Mock()
    api = client.docker_client.api
    api.stats.return_value = {"memory_stats": {"usage": 80}, "pids_stats": {"current": 99}}
    api.containers.return_value = [{"SizeRw": 87}]
    session = Mock()
    session._inner.state.container_id = "fixture"
    notes: list[str] = []
    ready = asyncio.Event()

    def sink(msg: str) -> None:
        notes.append(msg)
        if len(notes) == 3:
            ready.set()

    watch = asyncio.create_task(LimitNotices("demo", tmp_path, sink).monitor(client, session))
    try:
        await asyncio.wait_for(ready.wait(), timeout=3)
    finally:
        watch.cancel()
        await asyncio.gather(watch, return_exceptions=True)
    assert all(t in " ".join(notes) for t in ("memory bytes", "processes", "writable layer"))
    api.containers.assert_called_once_with(all=True, filters={"id": "fixture"}, size=True)


@pytest.mark.asyncio
async def test_budget_notices_and_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ledger = Mock()
    monkeypatch.setattr("strix.core.hooks.get_global_report_state", lambda: ledger)
    notes: list[str] = []
    limits = LimitNotices("demo", tmp_path, notes.append)
    hooks = ReportUsageHooks(model="fixture", max_budget_usd=0.01, max_turns=5, notices=limits)
    ctx = Mock()
    ctx.context = {"agent_id": "fixture"}
    ctx.usage.requests = 3
    await hooks.on_llm_start(ctx, Mock(), None, [])
    for value in (0, 0, 0.008, 0.009):
        ledger.get_total_llm_cost.return_value = value
        await hooks.on_llm_end(ctx, Mock(), Mock())
    ledger.get_total_llm_cost.return_value = 0.01
    with pytest.raises(BudgetExceededError):
        await hooks.on_llm_end(ctx, Mock(), Mock())
    assert len(notes) == 4
    assert all("run demo" in msg for msg in notes)
    assert all(
        k in " ".join(notes) for k in ("turns per agent", "No positive cost", "budget USD", "100%")
    )
    runtime = Mock()
    for message in notes:
        GoTuiRuntime.capture_status(runtime, message)
    assert runtime.controller.add_message.call_count == 4
    hooks.extend_budget()
    await hooks.on_llm_end(ctx, Mock(), Mock())


@pytest.mark.asyncio
async def test_child_cancellation_and_failed_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = tmp_path / "run.json"
    original.write_text('{"status":"interrupted"}')
    coordinator = AgentCoordinator()
    coordinator.parent_of = {"root": None, "idle": "root"}
    task = asyncio.create_task(asyncio.sleep(60))
    coordinator.runtimes["idle"] = AgentRuntime(task=task)
    await coordinator.cancel_descendants("root")
    assert task.cancelled()
    client = SimpleNamespace(delete=AsyncMock(side_effect=RuntimeError("fixture failure")))
    monkeypatch.setitem(
        session_manager._SESSION_CACHE, "demo", {"client": client, "session": object()}
    )
    notes: list[str] = []
    limits = LimitNotices("demo", tmp_path, notes.append)
    limits.cleanup(await session_manager.cleanup("demo"), interrupted=True)
    assert "cleanup failed" in notes[0] and "completed" not in notes[0]
    assert json.loads((tmp_path / "limits.json").read_text()) == notes
    assert json.loads(original.read_text())["status"] == "interrupted"


def test_bounded_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_INPUT_MAX_BYTES", "16")
    monkeypatch.setenv("STRIX_WORKSPACE_MAX_BYTES", "20")
    path = tmp_path / "dummy.json"
    path.write_text("a" * 17)
    with pytest.raises(ValueError, match="16"):
        utils.read_target_list_file(str(path))
    with pytest.raises(ValueError, match="16"):
        load_spec(path)
    item = {"source_path": str(path), "workspace_path": "/workspace/file"}
    with pytest.raises(ValueError, match="available"):
        utils.read_workspace_files([item, item])
    response = Mock(status_code=200)
    response.iter_content.return_value = [b"1" * 10, b"2" * 10]
    with pytest.raises(SpecParseError, match="16"):
        _read_postman_response(response, "dummy")
    monkeypatch.delenv("STRIX_INPUT_MAX_BYTES")
    path.write_text("entry\n" * 10001)
    with pytest.raises(ValueError, match="10000"):
        utils.read_target_list_file(str(path))
    with pytest.raises(yaml.YAMLError, match="depth"):
        limited_yaml("[" * 100 + "0" + "]" * 100)
    assert limited_yaml("a: &a [1]\nb: *a")["b"] == [1]
