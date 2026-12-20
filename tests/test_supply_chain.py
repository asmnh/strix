"""Lockfile checks plus an optional comparison against a locally built wheel."""

import hashlib
import json
import os
import re
import tomllib
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_missing_bake_contexts_have_no_registry_fallback() -> None:
    bake = (ROOT / "supply_chain/docker-bake.hcl").read_text()
    wheel = (ROOT / "supply_chain/Dockerfile.wheel").read_text()
    package = (ROOT / "supply_chain/Dockerfile.package").read_text()
    controller = (ROOT / "containers/boundary/Dockerfile.controller").read_text()
    for target, recipe in (
        ("tui", wheel),
        ("viewer", wheel),
        ("wheel", package),
        ("package", controller),
    ):
        assert f'local_{target} = "target:{target}"' in bake
        assert f"FROM scratch AS local_{target}\n" in recipe
    assert "COPY --from=local_viewer /index.html" in wheel
    assert "COPY --from=local_tui /strix-tui" in wheel
    assert "ARG CONTROLLER_BASE=local_package" in controller


def test_python_lock() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    assert project["tool"]["uv"]["exclude-newer"] == "14 days"
    assert lock["options"]["exclude-newer-span"] == "P14D"
    for package in lock["package"]:
        if package["name"] == "strix-agent":
            assert package["source"] == {"editable": "."}
            continue
        assert package["source"] == {"registry": "https://pypi.org/simple"}
        for artifact in [
            *package.get("wheels", []),
            *([package["sdist"]] if "sdist" in package else []),
        ]:
            assert artifact["url"].startswith("https://files.pythonhosted.org/")
            assert re.fullmatch("sha256:[0-9a-f]{64}", artifact["hash"])
            assert datetime.fromisoformat(artifact["upload-time"]) <= datetime.now(UTC) - timedelta(
                days=14
            )


def test_ui_locks() -> None:
    frontend = ROOT / "strix/interface/viewer/frontend"
    project = json.loads((frontend / "package.json").read_text())
    locked = json.loads((frontend / "package-lock.json").read_text())["packages"]
    for group in ("dependencies", "devDependencies"):
        assert locked[""][group] == project[group]
        for name, version in project[group].items():
            assert version == locked[f"node_modules/{name}"]["version"]
    for path, item in locked.items():
        if path and item.get("inBundle"):
            parent = locked[path.rsplit("/node_modules/", 1)[0]]
            assert parent["integrity"].startswith("sha512-")
        elif path:
            assert item["integrity"].startswith("sha512-")
            assert item["resolved"].startswith("https://registry.npmjs.org/")
    source = ROOT / "strix/interface/tui"
    checksums = (source / "go.sum").read_text()
    for line in (source / "go.mod").read_text().splitlines():
        if line.startswith("\t"):
            module, version, *_ = line.split()
            assert f"{module} {version} h1:" in checksums
            assert f"{module} {version}/go.mod h1:" in checksums


@pytest.mark.skipif("STRIX_WHEEL_DIR" not in os.environ, reason="requires local Bake output")
def test_local_wheel_matches_checkout() -> None:
    output = Path(os.environ["STRIX_WHEEL_DIR"])
    (wheel,) = output.glob("strix_agent-*.whl")
    checksum = hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert (output / "SHA256SUMS").read_text().split() == [checksum, wheel.name]
    excluded = (
        "strix/interface/viewer/frontend/",
        "strix/interface/tui/cmd/",
        "strix/interface/tui/internal/",
    )
    files = {
        file.relative_to(ROOT).as_posix()
        for file in (ROOT / "strix").rglob("*")
        if file.is_file() and "__pycache__" not in file.parts
    }
    source = {
        name
        for name in files
        if not name.startswith(excluded)
        and name not in {"strix/interface/tui/go.sum", "strix/interface/tui/go.mod"}
    }
    sidecar = "strix/bin/strix-tui"
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert {n for n in names if n.startswith("strix/")} == source | {sidecar}
        for name in source:
            assert archive.read(name) == (ROOT / name).read_bytes()
        assert archive.getinfo(sidecar).external_attr >> 16 & 0o111
        (license_file,) = [n for n in names if n.endswith(".dist-info/licenses/LICENSE")]
        assert archive.read(license_file) == (ROOT / "LICENSE").read_bytes()
