"""Controller-local limit diagnostics. No prompts, request details or outbound traffic."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from strix.report.writer import atomic_write_text


if TYPE_CHECKING:
    from pathlib import Path

    from strix.runtime.status import StatusSink


logger = logging.getLogger(__name__)


def _size(name: str) -> int:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return 0
    match = re.fullmatch(r"([0-9]{1,19})([kmgt]?)b?", raw)
    if match:
        size = int(match[1]) * 1024 ** " kmgt".index(match[2] or " ")
        if 0 < size < 2**63:
            return size
    raise ValueError(f"{name} requires a positive size in bytes or with a k/m/g/t suffix")


def docker_limits() -> dict[str, Any]:
    options: dict[str, Any] = {}
    for key, name in (
        ("mem_limit", "MEM_LIMIT"),
        ("shm_size", "SHM_SIZE"),
        ("storage_opt", "STORAGE_SIZE"),
    ):
        size = _size("STRIX_SANDBOX_" + name)
        if size:
            options[key] = {"size": str(size)} if key == "storage_opt" else size
    raw = os.getenv("STRIX_SANDBOX_PIDS_LIMIT", "").strip()
    if raw:
        if not re.fullmatch("[0-9]{1,10}", raw) or not 0 < int(raw) < 2**31:
            raise ValueError("STRIX_SANDBOX_PIDS_LIMIT must be a positive integer")
        options["pids_limit"] = int(raw)
    raw = os.getenv("STRIX_SANDBOX_CPUS", "").strip()
    if raw:
        try:
            cpus = float(raw)
        except ValueError:
            cpus = 0
        if not math.isfinite(cpus) or not 1 <= cpus * 1e9 < 2**63:
            raise ValueError("STRIX_SANDBOX_CPUS must be positive and finite")
        options["nano_cpus"] = int(cpus * 1e9)
    return options


@dataclass
class LimitNotices:
    run: str
    directory: Path
    sink: StatusSink | None
    _seen: set[tuple[str, int]] = field(default_factory=set)
    _messages: list[str] = field(default_factory=list)

    def notify(self, message: str) -> None:
        text = f"Warning: run {self.run} — {message}"
        logger.warning("%s", text)
        self._messages = [*self._messages, text][-32:]
        try:
            atomic_write_text(self.directory / "limits.json", json.dumps(self._messages, indent=2))
        except OSError:
            logger.exception("Could not save local limit notices")
        if self.sink:
            try:
                self.sink(text)
            except Exception:
                logger.exception("Could not display local limit notice")

    def once(self, name: str, message: str, stage: int = 0) -> None:
        key = (name, stage)
        if key not in self._seen:
            self._seen.add(key)
            self.notify(message)

    def threshold(self, name: str, used: float, limit: float) -> None:
        if limit > 0 and used >= limit * 0.8:
            stage = 100 if used >= limit else 80
            self.once(
                f"{name}/{limit}", f"{name} {used:g} of {limit:g} ({used / limit:.0%})", stage
            )

    def cleanup(self, disposition: str, *, interrupted: bool) -> None:
        if interrupted or disposition != "cleanup completed":
            self.notify(f"Sandbox disposition: {disposition}")

    def usage(self, cost: float, limit: float | None) -> None:
        if limit is None:
            return
        if not math.isfinite(cost) or cost <= 0:
            self.once(
                "cost",
                f"No positive cost reported. The USD {limit:g} limit may not stop this run. "
                "Check turn and container limits.",
            )
        else:
            self.threshold("budget USD", cost, limit)

    async def monitor(self, client: Any, session: Any) -> None:
        keys = {"mem_limit", "pids_limit", "storage_opt"}
        try:
            options = docker_limits()
            if not keys.intersection(options):
                return
            identifier = session._inner.state.container_id
            if not identifier:
                self.once("stats", "Resource samples unavailable. Check daemon limits locally.")
                return
            api = client.docker_client.api
            while True:
                if "mem_limit" in options or "pids_limit" in options:
                    data = await asyncio.to_thread(
                        api.stats, identifier, stream=False, one_shot=True
                    )
                    for key, section, field_name, label in (
                        ("mem_limit", "memory_stats", "usage", "memory bytes"),
                        ("pids_limit", "pids_stats", "current", "processes"),
                    ):
                        if key in options:
                            self.threshold(label, data[section][field_name], options[key])
                if "storage_opt" in options:
                    (info,) = await asyncio.to_thread(
                        api.containers, all=True, filters={"id": identifier}, size=True
                    )
                    self.threshold(
                        "writable layer bytes", info["SizeRw"], int(options["storage_opt"]["size"])
                    )
                await asyncio.sleep(30)
        except Exception:
            logger.exception("Resource sampling failed")
            self.once("stats", "Resource samples unavailable. Check daemon limits locally.")
