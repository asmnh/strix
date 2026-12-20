"""Network choices for dedicated containers and ordinary installations."""

from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from strix.core.storage import dedicated


_SOCKET = Path("/run/strix-dind/docker.sock")


class ViewerAddress(NamedTuple):
    bind: tuple[str, int]
    operator_host: str
    published: bool


def viewer_address(host: str, port: int) -> ViewerAddress:
    if not dedicated():
        return ViewerAddress((host, port), host, published=False)
    if host != "127.0.0.1":
        raise ValueError("The dedicated viewer only supports a local operator endpoint")
    if "STRIX_NETWORK_POLICY" not in os.environ:
        return ViewerAddress((host, port), host, published=False)
    if os.environ.get("STRIX_NETWORK_POLICY") != "1" or not os.environ.get("STRIX_DIND_PROJECT"):
        raise ValueError("Missing or invalid dedicated network settings")
    published = int(os.environ.get("STRIX_VIEWER_PORT", ""))
    if not 1024 <= published <= 65535 or published == 48080 or port not in (0, published):
        raise ValueError("Select the viewer port in the network overlay")
    # Standalone viewing can skip the scan's Docker preflight. Never widen a
    # workstation listener based on copied Compose environment values alone.
    if os.environ.get("DOCKER_HOST") != f"unix://{_SOCKET}" or not _SOCKET.is_socket():
        raise ValueError("The published viewer needs the dedicated controller socket")
    # Docker forwards Mac loopback to eth0 in the shared network namespace.
    # The daemon's input rules restrict the listener to loopback and the forwarder.
    return ViewerAddress(("0.0.0.0", published), host, published=True)


def sandbox_network(value: str) -> str | None:
    network = value.strip()
    if dedicated() and network not in {"", "bridge"}:
        raise ValueError("Dedicated sessions require the nested default bridge")
    # Keep the default bridge implicit so the SDK publishes its loopback proxy.
    return None if dedicated() else network or None
