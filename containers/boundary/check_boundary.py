"""Read-only controller preflight. No scan, image or container operations."""

import os
import shutil
import stat
import sys
from contextlib import closing
from pathlib import Path

from strix.runtime.docker_connection import (
    DIND_HOST,
    DockerConnectionError,
    connect_docker,
    resolve_docker_endpoint,
)


def main() -> None:
    if os.geteuid() == 0 or shutil.which("docker") != "/usr/local/bin/docker":
        raise SystemExit("Expected a non-root controller with the packaged Docker CLI")
    if Path("/var/run/docker.sock").exists():
        raise SystemExit("Unexpected default Docker socket in controller")
    status = Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
    fields = dict(line.split(":", 1) for line in status if ":" in line)
    if fields["NoNewPrivs"].strip() != "1" or int(fields["CapEff"], 16) != 0:
        raise SystemExit("Controller privilege restrictions are missing")

    # Never enter normal Docker discovery, even if both variables are absent.
    if not os.environ.get("STRIX_DIND_PROJECT") or os.environ.get("DOCKER_HOST") != DIND_HOST:
        raise SystemExit("Dedicated daemon configuration missing")
    endpoint = resolve_docker_endpoint()
    if not endpoint.required_label:
        raise SystemExit("Dedicated daemon identity check unavailable")
    socket = Path(DIND_HOST.removeprefix("unix://")).lstat()
    if (
        not stat.S_ISSOCK(socket.st_mode)
        or socket.st_uid != 0
        or socket.st_gid not in os.getgroups()
        or stat.S_IMODE(socket.st_mode) != 0o660
    ):
        raise SystemExit("Unexpected Docker socket type, owner, group or mode")

    with closing(connect_docker()) as client:
        if not client.ping():
            raise SystemExit("Private Docker endpoint did not respond")
    sys.stdout.write("Project label, controller privileges and socket permissions match.\n")


if __name__ == "__main__":
    try:
        main()
    except (DockerConnectionError, OSError) as exc:
        raise SystemExit(f"Boundary check failed: {exc}") from None
