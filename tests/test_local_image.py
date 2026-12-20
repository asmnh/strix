"""Missing sandbox images must never trigger a registry lookup or pull."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from docker.errors import DockerException, ImageNotFound

from strix.config.settings import RuntimeSettings
from strix.core import storage
from strix.interface import environment
from strix.runtime.docker_client import StrixDockerSandboxClient
from strix.runtime.local_image import local_image_id, verify_sandbox_ca


_ID = "sha256:" + "a" * 64


@pytest.fixture(autouse=True)
def approval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(storage, "settings_dir", lambda: tmp_path)
    path = tmp_path / "sandbox-approval.json"
    path.write_text(
        json.dumps(
            {
                "image_id": _ID,
                "ca_sha256": "b" * 64,
                "created_utc": "2026-01-01T00:00:00Z",
                "builder": "fixture",
            }
        )
    )
    return path


@pytest.mark.parametrize("error", [ImageNotFound("missing"), DockerException("offline")])
def test_preflight_stops_without_a_local_image(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], error: DockerException
) -> None:
    client = Mock()
    client.images.get.side_effect = error
    monkeypatch.setattr(environment, "check_docker_connection", lambda: client)
    with pytest.raises(SystemExit) as stopped:
        environment.require_local_image()
    assert stopped.value.code == 1
    assert "SANDBOX IMAGE UNAVAILABLE" in capsys.readouterr().out
    client.close.assert_called_once()
    client.api.pull.assert_not_called()
    client.images.pull.assert_not_called()


def test_preflight_accepts_existing_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRIX_IMAGE", raising=False)
    assert RuntimeSettings().image == "strix-sandbox:dev"
    client = Mock()
    client.images.get.return_value.id = _ID
    monkeypatch.setattr(environment, "check_docker_connection", lambda: client)
    environment.require_local_image()
    client.close.assert_called_once()
    client.images.pull.assert_not_called()


def test_empty_selection_and_missing_id_are_rejected() -> None:
    client = Mock()
    with pytest.raises(ValueError, match="STRIX_IMAGE"):
        local_image_id(client, " ")
    client.images.get.assert_not_called()
    client.images.get.return_value.id = None
    with pytest.raises(ValueError, match="ID"):
        local_image_id(client, "local")


@pytest.mark.asyncio
async def test_image_removed_after_preflight() -> None:
    client = Mock()
    client.images.get.side_effect = ImageNotFound("removed")
    backend = StrixDockerSandboxClient(client)
    with pytest.raises(ValueError, match="missing"):
        await backend._create_container("local")
    client.images.pull.assert_not_called()
    client.containers.create.assert_not_called()


@pytest.mark.asyncio
async def test_creation_uses_the_inspected_id(monkeypatch: pytest.MonkeyPatch) -> None:
    verify = Mock()
    monkeypatch.setattr("strix.runtime.docker_client.verify_sandbox_ca", verify)
    client = Mock()
    client.images.get.return_value = SimpleNamespace(id=_ID)
    backend = StrixDockerSandboxClient(client)
    await backend._create_container("local")
    verify.assert_called_once_with(client.containers.create.return_value, _ID)
    client.images.get.assert_called_once_with("local")
    assert client.containers.create.call_args.kwargs["image"] == _ID
    client.images.pull.assert_not_called()


def test_update_paths_removed() -> None:
    package = Path(__file__).resolve().parents[1] / "strix"
    assert not (package / "interface/update_check.py").exists()
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for marker in ("start_background_check", "self_update(", "--update", ".images.pull("):
            assert marker not in text, (path, marker)


@pytest.mark.asyncio
async def test_tag_drift_rejected_before_creation(approval: Path) -> None:
    client = Mock()
    client.images.get.return_value.id = _ID
    assert local_image_id(client, "local") == _ID
    client.images.get.return_value.id = "sha256:" + "c" * 64
    with pytest.raises(ValueError, match="approval"):
        await StrixDockerSandboxClient(client)._create_container("local")
    client.containers.create.assert_not_called()
    approval.unlink()
    with pytest.raises(ValueError, match="approval"):
        local_image_id(client, "local")
    client.images.pull.assert_not_called()


@pytest.mark.asyncio
async def test_invalid_archive_removes_stopped_container() -> None:
    client = Mock()
    client.images.get.return_value.id = _ID
    container = client.containers.create.return_value
    container.get_archive.return_value = ([b"x" * 65537], {})
    with pytest.raises(ValueError, match="archive"):
        await StrixDockerSandboxClient(client)._create_container("local")
    container.start.assert_not_called()
    container.remove.assert_called_once_with(v=True)


@pytest.mark.skipif("STRIX_TEST_CA_ID" not in os.environ, reason="requires Docker CA archives")
@pytest.mark.parametrize("index", [1, 2])
def test_local_ca_archive(approval: Path, index: int) -> None:
    image = os.environ["STRIX_TEST_CA_ID"]
    data = {
        "builder": "phase4-fixture",
        "created_utc": os.environ["STRIX_TEST_CA_CREATED"],
        "ca_sha256": os.environ["STRIX_TEST_CA_FP"],
        "image_id": image,
    }
    approval.write_text(json.dumps(data))
    container = Mock()

    def get(path: str) -> tuple[list[bytes], dict[str, str]]:
        return [(Path("/evidence") / f"{index}-{Path(path).name}.tar").read_bytes()], {}

    container.get_archive.side_effect = get
    verify_sandbox_ca(container, image)
    # A matching marker alone must never suffice.
    fingerprint = data["ca_sha256"]
    data["ca_sha256"] = "f" * 64
    approval.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="marker"):
        verify_sandbox_ca(container, image)

    def wrong_marker(path: str) -> tuple[list[bytes], dict[str, str]]:
        chunks, meta = get(path)
        return [chunks[0].replace(fingerprint.encode(), data["ca_sha256"].encode())], meta

    container.get_archive.side_effect = wrong_marker
    with pytest.raises(ValueError, match="fingerprint"):
        verify_sandbox_ca(container, image)
