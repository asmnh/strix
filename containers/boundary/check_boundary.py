"""Run the controller preflight or a local operator command."""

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


def check_boundary() -> None:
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


def main(argv: list[str]) -> None:
    if argv[:1] == ["strix"]:
        argv = argv[1:]
    if not argv:
        check_boundary()
    elif argv in (["--help"], ["-h"]):
        print(
            "Controller commands (optional strix prefix)\n"
            "  No arguments     Check daemon identity and privileges, then exit\n"
            "  --version        Show the packaged version\n"
            "  view [RUN]       Run preflight, then serve saved reports\n"
            "  review-ca        Verify public CA files and print a draft record"
        )
    elif argv in (["--version"], ["-v"]):
        from strix.version import get_version  # noqa: PLC0415

        print(f"strix {get_version()}")
    elif argv[0] == "review-ca":
        from strix.interface.ca_review import run_ca_review  # noqa: PLC0415

        run_ca_review(argv[1:])
    elif argv[0] == "view":
        if argv[1:] not in (["--help"], ["-h"]):
            check_boundary()
        from strix.interface.viewer.cli import run_view  # noqa: PLC0415

        run_view(["--no-open", *argv[1:]])
    else:
        raise SystemExit("Unsupported controller command. Use --help for local commands.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (DockerConnectionError, OSError, ValueError) as exc:
        raise SystemExit(f"Controller error: {exc}") from None
