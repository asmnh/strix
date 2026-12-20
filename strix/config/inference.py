"""Launch-scoped model egress policy. Never serialize this with connection settings."""

from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit


if TYPE_CHECKING:
    import argparse

    import httpx

    from strix.config.settings import Settings


_BUILD_MODE = Path("/etc/strix-inference-mode")
_MODES = ("private", "hosted")
_mode = "private"
_PRIVATE = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)


class InferenceError(ValueError):
    """The selected mode cannot safely use this route."""


def add_mode_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--inference-mode",
        choices=_MODES,
        action="append",
        help="Override the controller's inference policy for this invocation only.",
    )


def select_mode(overrides: list[str] | None) -> str:
    """Resolve afresh even on resume. Return a credential-free startup message."""
    global _mode  # noqa: PLW0603
    _mode = "private"
    try:
        default = _BUILD_MODE.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        default = "private"
    except (OSError, UnicodeError) as exc:
        raise InferenceError("Cannot read the controller inference default.") from exc
    if default not in _MODES:
        raise InferenceError("Invalid controller inference default.")
    if overrides and (len(overrides) != 1 or overrides[0] not in _MODES):
        raise InferenceError("Specify --inference-mode exactly once if overriding the build.")
    _mode = overrides[0] if overrides else default
    source = "launch flag" if overrides else "build default"
    return f"Inference mode: {_mode} ({source})"


def private() -> bool:
    return _mode == "private"


def require_hosted() -> None:
    if private():
        raise InferenceError("Provider sign-in and token refresh require hosted inference.")


def check_model(name: str | None) -> None:
    """Only the native HTTP transport can be pinned to the private base."""
    if not private():
        return
    if not name or not name.strip():
        raise InferenceError("Set STRIX_LLM to a model on the private endpoint.")
    prefix, slash, suffix = name.partition("/")
    if slash and (prefix != "openai" or not suffix.strip()):
        raise InferenceError(
            "Private inference requires a bare or openai/ model on a private compatible endpoint."
        )


def private_base(value: str | None) -> str:
    """Pin literal addresses. Never resolve a name and then reconnect by name."""
    error = InferenceError("Private inference requires an explicit private HTTP(S) API base.")
    if not value or any(char.isspace() or ord(char) < 32 for char in value):
        raise error
    if any(char in value for char in ("@", "?", "#", "\\", "%")):
        raise error
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
        gateway = host == "host.docker.internal"
        if gateway:
            host = os.environ.get("STRIX_GATEWAY_IPV4", "")
        address = ipaddress.ip_address("127.0.0.1" if host == "localhost" else (host or ""))
    except ValueError:
        raise error from None
    if parts.scheme not in {"http", "https"} or port == 0:
        raise error
    if not any(address in net for net in _PRIVATE) and not (
        gateway and address in ipaddress.ip_network("198.18.0.0/15")
    ):
        raise error
    authority = f"[{address}]" if address.version == 6 else str(address)
    if port:
        authority += f":{port}"
    return parts._replace(netloc=authority).geturl()


def validate_routes(settings: Settings) -> None:
    """Check all configured paths before the first request, including deferred judges."""
    if not private():
        return
    llm = settings.llm
    check_model(llm.model)
    private_base(llm.api_base)
    for name in llm.effort_models:
        check_model(name)
    if settings.dedupe.model:
        check_model(settings.dedupe.model)
        private_base(settings.dedupe.api_base or llm.api_base)
    approval = settings.action_approvals
    if approval.enabled:
        check_model(approval.model or llm.model)
        private_base(approval.api_base or llm.api_base)


def private_http_client(base: str) -> httpx.AsyncClient:
    """Check the final SDK request too, including retries. No proxy or redirect handoff."""
    import httpx  # noqa: PLC0415 - keep auth status and parser startup lightweight

    origin = httpx.URL(private_base(base))

    async def verify(request: httpx.Request) -> None:
        url = request.url
        if (
            url.scheme != origin.scheme
            or url.netloc != origin.netloc
            or url.userinfo
            or request.headers.get("host") != origin.netloc.decode("ascii")
        ):
            raise InferenceError("Model request left its private origin.")

    async def reject_redirect(response: httpx.Response) -> None:
        if response.is_redirect:
            raise InferenceError("Private model redirects are disabled.")

    return httpx.AsyncClient(
        trust_env=False,
        follow_redirects=False,
        event_hooks={"request": [verify], "response": [reject_redirect]},
    )
