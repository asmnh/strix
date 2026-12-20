"""Run directory path helpers."""

from __future__ import annotations

from pathlib import Path

from strix.core import storage


RUNS_DIR_NAME = "strix_runs"
RUNTIME_STATE_DIR_NAME = ".state"
RUN_RECORD_FILENAME = "run.json"


def run_dir_for(run_name: str, *, cwd: Path | None = None) -> Path:
    base = runs_base_dir(cwd=cwd)
    if storage.dedicated():
        path = base / storage.component(run_name)
        for item in (path, runtime_state_dir(path), run_record_path(path)):
            if item.is_symlink():
                raise ValueError(f"Refusing a linked run path: {item}")
    return base / run_name


def runtime_state_dir(run_dir: Path) -> Path:
    return run_dir / RUNTIME_STATE_DIR_NAME


def run_record_path(run_dir: Path) -> Path:
    return run_dir / RUN_RECORD_FILENAME


def runs_base_dir(*, cwd: Path | None = None) -> Path:
    if storage.dedicated():
        base = storage.STATE / RUNS_DIR_NAME
        if base.resolve() != base:
            raise ValueError("The controller run directory must not be linked")
        return base
    base = cwd or Path.cwd()
    return base / RUNS_DIR_NAME


def runs_label() -> str:
    return str(runs_base_dir()) if storage.dedicated() else f"./{RUNS_DIR_NAME}"


def latest_run_dir(*, cwd: Path | None = None) -> Path | None:
    base = runs_base_dir(cwd=cwd)
    if not base.is_dir():
        return None
    candidates = [child for child in base.iterdir() if has_run_record(child)]
    if not candidates:
        return None
    # run.json is rewritten on status/end changes, so its mtime tracks activity
    # more reliably than the directory mtime (a live run sorts to the top).
    return max(candidates, key=lambda child: run_record_path(child).stat().st_mtime)


def has_run_record(child: Path) -> bool:
    if storage.dedicated():
        try:
            if run_dir_for(child.name) != child:
                return False
        except (ValueError, OSError, RuntimeError):
            return False
    return run_record_path(child).is_file()
