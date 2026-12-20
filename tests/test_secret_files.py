from __future__ import annotations

import json
import os
import stat
import sys
from typing import TYPE_CHECKING

import pytest

from strix.utils.secret_files import SECRET_FILE_MODE, read_secret_object, write_secret_text


if TYPE_CHECKING:
    from pathlib import Path


posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="POSIX permission bits are not modelled on Windows"
)


def test_content_round_trips(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "auth.json"
    payload = json.dumps({"token": "s3cret", "refresh": "r3fresh"})
    write_secret_text(target, payload)
    assert json.loads(target.read_text(encoding="utf-8"))["token"] == "s3cret"  # noqa: S105


@posix_only
def test_file_is_owner_only(tmp_path: Path) -> None:
    target = tmp_path / "auth.json"
    write_secret_text(target, "{}")
    assert stat.S_IMODE(target.stat().st_mode) == SECRET_FILE_MODE


@posix_only
def test_a_permissive_umask_cannot_widen_the_file(tmp_path: Path) -> None:
    previous = os.umask(0)
    try:
        target = tmp_path / "auth.json"
        write_secret_text(target, "{}")
        assert stat.S_IMODE(target.stat().st_mode) == SECRET_FILE_MODE
    finally:
        os.umask(previous)


@posix_only
def test_a_stale_temporary_does_not_leak_its_mode(tmp_path: Path) -> None:
    target = tmp_path / "auth.json"
    stale = target.with_suffix(target.suffix + ".tmp")
    stale.write_text("leftover", encoding="utf-8")
    stale.chmod(0o666)

    write_secret_text(target, "{}")
    assert stat.S_IMODE(target.stat().st_mode) == SECRET_FILE_MODE
    assert stale.read_text() == "leftover"


def test_overwriting_an_existing_record_keeps_it_restricted(tmp_path: Path) -> None:
    target = tmp_path / "auth.json"
    write_secret_text(target, json.dumps({"v": 1}))
    write_secret_text(target, json.dumps({"v": 2}))
    assert json.loads(target.read_text(encoding="utf-8"))["v"] == 2
    if sys.platform != "win32":
        assert stat.S_IMODE(target.stat().st_mode) == SECRET_FILE_MODE


def test_linked_store_preserves_relative_links_and_replaces_target(tmp_path: Path) -> None:
    target = tmp_path / "private" / "real.json"
    target.parent.mkdir()
    target.write_text('{"v": 1}')
    link = tmp_path / "alias"
    link.symlink_to(target.relative_to(tmp_path))
    assert read_secret_object(link) == {"v": 1}
    write_secret_text(link, '{"v": 2}')
    assert link.is_symlink()
    assert link.resolve() == target.resolve()
    assert read_secret_object(target) == {"v": 2}
    if sys.platform != "win32":
        assert stat.S_IMODE(target.stat().st_mode) == SECRET_FILE_MODE


def test_linked_store_accepts_missing_target_but_rejects_malformed_data(tmp_path: Path) -> None:
    target = tmp_path / "missing.json"
    link = tmp_path / "alias"
    link.symlink_to(target)
    assert read_secret_object(link) == {}
    write_secret_text(link, "{}")
    assert link.is_symlink()
    assert target.read_text() == "{}"
    target.write_text("{broken")
    with pytest.raises(ValueError, match="Invalid JSON"):
        read_secret_object(link)
    assert target.read_text() == "{broken"


def test_write_failure_preserves_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "state" / "settings.json"
    write_secret_text(target, "{}")
    if sys.platform != "win32":
        assert stat.S_IMODE(target.parent.stat().st_mode) == 0o700

    def fail(_fd: int) -> None:
        raise OSError("fixture disk failure")

    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(OSError):
        write_secret_text(target, "new")
    assert list(target.parent.iterdir()) == [target]
    assert target.read_text() == "{}"
