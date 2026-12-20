"""Network contract tests without a live daemon, viewer or application."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from strix.core.network import sandbox_network, viewer_address
from strix.runtime import docker_connection as connection


@pytest.fixture(autouse=True)
def controller(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_DIND_PROJECT", "fixture")
    monkeypatch.setenv("DOCKER_HOST", connection.DIND_HOST)
    monkeypatch.setenv("STRIX_NETWORK_POLICY", "1")
    monkeypatch.setenv("STRIX_VIEWER_PORT", "18983")
    for key in ("DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
        monkeypatch.delenv(key, raising=False)


def test_native_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("STRIX_DIND_PROJECT", "DOCKER_HOST", "STRIX_NETWORK_POLICY"):
        monkeypatch.delenv(key)
    assert viewer_address("localhost", 0) == (("localhost", 0), "localhost", False)
    assert sandbox_network(" custom ") == "custom"


def test_disconnected_viewer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRIX_NETWORK_POLICY")
    assert viewer_address("127.0.0.1", 0) == (("127.0.0.1", 0), "127.0.0.1", False)


@pytest.mark.parametrize("port", [0, 18983])
def test_operator_url_always_uses_mac_loopback(monkeypatch: pytest.MonkeyPatch, port: int) -> None:
    monkeypatch.setattr(Path, "is_socket", lambda _self: True)
    assert viewer_address("127.0.0.1", port) == (("0.0.0.0", 18983), "127.0.0.1", True)


def test_viewer_rejects_copied_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "is_socket", lambda _self: False)
    with pytest.raises(ValueError, match="controller socket"):
        viewer_address("127.0.0.1", 0)


@pytest.mark.parametrize("setting", ["", "http", "0", "443", "48080", "65536"])
def test_bad_publication(monkeypatch: pytest.MonkeyPatch, setting: str) -> None:
    monkeypatch.setenv("STRIX_VIEWER_PORT", setting)
    with pytest.raises(ValueError):
        viewer_address("127.0.0.1", 0)


def test_viewer_rejects_overrides() -> None:
    with pytest.raises(ValueError):
        viewer_address("0.0.0.0", 0)
    with pytest.raises(ValueError):
        viewer_address("127.0.0.1", 7777)


@pytest.mark.parametrize("network", ["host", "container:other", "custom"])
def test_bridge_is_required(network: str) -> None:
    assert sandbox_network("bridge") is None
    assert sandbox_network("") is None
    with pytest.raises(ValueError):
        sandbox_network(network)


@pytest.mark.parametrize("key", ["STRIX_DIND_PROJECT", "DOCKER_HOST"])
def test_missing_identity(monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    monkeypatch.delenv(key)
    with pytest.raises(connection.DockerConnectionError):
        connection.resolve_docker_endpoint()


def test_unknown_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_NETWORK_POLICY", "unknown")
    with pytest.raises(connection.DockerConnectionError):
        connection.resolve_docker_endpoint()
    with pytest.raises(ValueError):
        viewer_address("127.0.0.1", 0)


@pytest.mark.parametrize("markers", [[], ["other"], ["filtered-v1", "filtered-v1"]])
def test_policy_checked_on_reconnect(monkeypatch: pytest.MonkeyPatch, markers: list[str]) -> None:
    client = Mock()
    monkeypatch.setattr(connection.docker, "DockerClient", Mock(return_value=client))
    project = "io.strix.dind.project=fixture"
    client.info.side_effect = [
        {"Labels": [project, "io.strix.dind.network=filtered-v1"]},
        {"Labels": [project, *(connection.NETWORK_LABEL + m for m in markers)]},
    ]
    assert connection.connect_docker() is client
    with pytest.raises(connection.DockerConnectionError, match="network policy"):
        connection.connect_docker()
    client.close.assert_called_once()


def test_disconnected_controller_rejects_connected_daemon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRIX_NETWORK_POLICY")
    client = Mock()
    monkeypatch.setattr(connection.docker, "DockerClient", Mock(return_value=client))
    client.info.return_value = {
        "Labels": ["io.strix.dind.project=fixture", "io.strix.dind.network=filtered-v1"]
    }
    with pytest.raises(connection.DockerConnectionError, match="network policy"):
        connection.connect_docker()
