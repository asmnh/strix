"""Policy tests use only synthetic settings, local HTTP fixtures and client construction."""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from strix.config import Settings, codex, inference, loader
from strix.config.models import StrixProvider, provider_for_model
from strix.interface.cli_args import parse_arguments
from strix.report.dedupe import resolve_dedupe_model


if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inference, "_mode", "private")
    monkeypatch.setattr(loader, "_cached", None)
    monkeypatch.setattr(loader, "_override", tmp_path / "settings.json")
    for key in list(os.environ):
        if key.upper().startswith(("LLM_", "STRIX_", "OPENAI_", "OLLAMA_", "LITELLM_BASE")):
            monkeypatch.delenv(key)


@pytest.mark.parametrize("override", [None, "private", "hosted"])
@pytest.mark.parametrize("interactive", [True, False])
async def test_launch_precedence(
    monkeypatch: pytest.MonkeyPatch,
    services: tuple[str, str, list[str]],
    override: str | None,
    *,
    interactive: bool,
) -> None:
    # Local checks run this matrix in both local controller images. Native builds default private.
    build = os.getenv("EXPECTED_BUILD_MODE", "private")
    argv = ["strix"] if interactive else ["strix", "-n", "-t", "https://fixture.invalid"]
    if override:
        argv.extend(["--inference-mode", override])
    monkeypatch.setattr(sys, "argv", argv)
    args = parse_arguments()
    assert args.non_interactive is not interactive
    message = inference.select_mode(args.inference_mode)
    assert (override or build) in message
    assert ("launch flag" if override else "build default") in message
    assert inference.private() == ((override or build) == "private")
    primary, secondary, hits = services
    settings = loader.load_settings()
    settings.llm.model = "openai/fixture"
    settings.llm.api_base = "https://provider.invalid"
    if inference.private():
        with pytest.raises(inference.InferenceError):
            inference.validate_routes(settings)
        with pytest.raises(inference.InferenceError):
            inference.require_hosted()
    else:
        inference.validate_routes(settings)
        inference.require_hosted()
    # Represent either service with a separate loopback listener. No real model requests.
    endpoint = primary if (override or build) == "private" else secondary
    settings.llm.api_base = endpoint
    inference.validate_routes(settings)
    provider = StrixProvider(base_url=endpoint, api_key="fixture")
    client = _client(provider.get_model(settings.llm.model))
    assert str(client.base_url).rstrip("/") == endpoint
    result = await client._client.get(f"{endpoint}/mode")
    assert result.status_code == httpx.codes.OK
    if inference.private():
        await client.close()
    assert hits == ["/v1/mode"]
    loader.persist_current()
    assert loader._override is not None
    assert json.loads(loader._override.read_text()) == {"env": {}}
    inference.select_mode(None)
    assert inference.private() == (build == "private")


def test_bad_policy_is_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    marker = tmp_path / "mode"
    monkeypatch.setattr(inference, "_BUILD_MODE", marker)
    inference.select_mode(["hosted"])
    with pytest.raises(inference.InferenceError):
        inference.select_mode(["private", "hosted"])
    assert inference.private()
    marker.write_text("invalid")
    with pytest.raises(inference.InferenceError):
        inference.select_mode(None)
    assert inference.private()


def test_no_ambient_hosted_permission(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_INFERENCE_MODE", "hosted")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    settings = loader.load_settings()
    with pytest.raises(inference.InferenceError):
        inference.validate_routes(settings)
    settings.llm.model = "openai/fixture"
    with pytest.raises(inference.InferenceError):
        inference.validate_routes(settings)
    with pytest.raises(inference.InferenceError):
        codex.get_valid_token()
    with pytest.raises(inference.InferenceError):
        codex._post_form({})


@pytest.mark.parametrize(
    "alias",
    ["LLM_API_BASE", "OPENAI_API_BASE", "OPENAI_BASE_URL", "LITELLM_BASE_URL", "OLLAMA_API_BASE"],
)
def test_private_aliases(alias: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(alias, "http://localhost:8210/v1")
    monkeypatch.setenv("STRIX_LLM", "openai/fixture")
    loader.check_inference_aliases()
    inference.validate_routes(loader.load_settings())
    monkeypatch.setenv("openai_base_url", "https://public.invalid")
    with pytest.raises(inference.InferenceError, match="Conflicting"):
        loader.check_inference_aliases()


def test_saved_aliases_are_checked() -> None:
    assert loader._override is not None
    loader._override.write_text(
        json.dumps(
            {
                "env": {
                    "LLM_API_BASE": "http://127.0.0.1",
                    "OPENAI_API_BASE": "https://public.invalid",
                }
            }
        )
    )
    with pytest.raises(inference.InferenceError, match="Conflicting"):
        loader.check_inference_aliases()


@pytest.mark.parametrize(
    "base",
    [
        None,
        "",
        "https://example.invalid",
        "https://8.8.8.8",
        "http://169.254.169.254",
        "https://user:pass@localhost",
        "http://localhost?secret=fixture",
        "ftp://localhost",
        "http://[::ffff:8.8.8.8]",
        "http://127.1",
        "http://host.docker.internal",
    ],
)
def test_ambiguous_or_public_destination(base: str | None) -> None:
    with pytest.raises(inference.InferenceError):
        inference.private_base(base)


def test_pinned_gateway(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIX_GATEWAY_IPV4", "198.19.249.254")
    assert (
        inference.private_base("http://host.docker.internal:8042") == "http://198.19.249.254:8042"
    )
    assert inference.private_base("http://[::1]:8000/v1") == "http://[::1]:8000/v1"


@pytest.mark.parametrize("route", ["main", "effort", "dedupe", "approval", "login", "adapter"])
def test_rejects_optional_routes_before_preflight(route: str) -> None:
    settings = Settings()
    settings.llm.model = "openai/fixture"
    settings.llm.api_base = "http://10.1.1.2:8080/v1"
    settings.llm.effort_models = ["fixture-small"]
    settings.dedupe.model = "openai/judge"
    settings.action_approvals.enabled = True
    inference.validate_routes(settings)
    if route == "main":
        settings.llm.api_base = "https://example.invalid"
    elif route == "effort":
        settings.llm.effort_models.append("chatgpt/remote")
    elif route == "dedupe":
        settings.dedupe.api_base = "https://example.invalid"
    elif route == "approval":
        settings.action_approvals.api_base = "https://example.invalid"
    elif route == "login":
        settings.llm.model = "chatgpt/remote"
    else:
        settings.llm.model = "litellm/provider/remote"
    with pytest.raises(inference.InferenceError):
        inference.validate_routes(settings)
    inference.select_mode(["hosted"])
    inference.validate_routes(settings)


@pytest.fixture
def services() -> Iterator[tuple[str, str, list[str]]]:
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            hits.append(self.path)
            if self.path.endswith("/redirect"):
                self.send_response(307)
                self.send_header("Location", secondary + "/other")
            else:
                self.send_response(503 if self.path.endswith("/failure") else 200)
                self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as first,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as second,
    ):
        primary = f"http://127.0.0.1:{first.server_port}/v1"
        secondary = f"http://127.0.0.1:{second.server_port}/v1"
        threads = [threading.Thread(target=server.serve_forever) for server in (first, second)]
        for thread in threads:
            thread.start()
        try:
            yield primary, secondary, hits
        finally:
            first.shutdown()
            second.shutdown()
            for thread in threads:
                thread.join()


async def test_transport_boundaries(
    services: tuple[str, str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    primary, secondary, hits = services
    monkeypatch.setenv("HTTP_PROXY", secondary)
    async with inference.private_http_client(primary) as client:
        assert (await client.get(primary + "/ok")).status_code == 200
        assert (await client.get(primary + "/failure")).status_code == 503
        with pytest.raises(inference.InferenceError):
            await client.get(primary + "/redirect", follow_redirects=True)
        with pytest.raises(inference.InferenceError):
            await client.get(secondary + "/other")
        with pytest.raises(inference.InferenceError):
            await client.get(primary + "/ok", headers={"Host": "other.invalid"})
    assert hits == ["/v1/ok", "/v1/failure", "/v1/redirect"]
    assert inference.private()


def _client(model: Any) -> Any:
    while hasattr(model, "_inner"):
        model = model._inner
    return model._client


async def test_actual_sdk_transport_bindings(services: tuple[str, str, list[str]]) -> None:
    primary, secondary, hits = services
    settings = loader.load_settings()
    settings.llm.model = "openai/main"
    settings.llm.api_key = "primary-fixture"
    settings.llm.api_base = primary
    settings.llm.extra_headers = {"X-Private": "only-main"}
    settings.dedupe.model = "openai/judge"
    settings.dedupe.api_base = secondary
    settings.llm.effort_models = ["child"]
    inference.validate_routes(settings)
    provider = StrixProvider()
    with pytest.raises(inference.InferenceError):
        provider.get_model("chatgpt/other")
    with pytest.raises(inference.InferenceError):
        StrixProvider(base_url="https://public.invalid")
    clients = [
        _client(provider.get_model("openai/main")),
        _client(provider_for_model("child", settings).get_model("child")),
        _client(resolve_dedupe_model(settings.dedupe, "openai/judge")),
        _client(StrixProvider(base_url=secondary).get_model("approval")),
    ]
    for index, client in enumerate(clients):
        async with client:
            base = primary if index < 2 else secondary
            assert str(client.base_url).rstrip("/") == base
            if index >= 2:
                assert client.api_key != settings.llm.api_key
                assert "X-Private" not in client.default_headers
            # Harmless HTTP marker through the exact transport, no inference request.
            response = await client._client.get(f"{base}/{index}")
            assert response.status_code == httpx.codes.OK
    assert hits == [f"/v1/{index}" for index in range(4)]
