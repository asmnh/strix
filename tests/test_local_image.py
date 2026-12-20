"""Missing sandbox images must never trigger a registry lookup or pull."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from docker.errors import DockerException, ImageNotFound

from strix.config.settings import RuntimeSettings
from strix.interface import environment
from strix.runtime.docker_client import StrixDockerSandboxClient
from strix.runtime.local_image import local_image_id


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
    client.images.get.return_value.id = "sha256:fixture"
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
async def test_creation_uses_the_inspected_id() -> None:
    client = Mock()
    client.images.get.return_value = SimpleNamespace(id="sha256:fixture")
    backend = StrixDockerSandboxClient(client)
    await backend._create_container("local")
    client.images.get.assert_called_once_with("local")
    assert client.containers.create.call_args.kwargs["image"] == "sha256:fixture"
    client.images.pull.assert_not_called()


def test_update_paths_removed() -> None:
    package = Path(__file__).resolve().parents[1] / "strix"
    assert not (package / "interface/update_check.py").exists()
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for marker in ("start_background_check", "self_update(", "--update", ".images.pull("):
            assert marker not in text, (path, marker)
