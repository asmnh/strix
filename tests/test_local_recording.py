"""Regression checks for the local-only recording surface."""

import os
from pathlib import Path

import pytest

from strix.config.settings import Settings
from strix.version import get_version


def test_litellm_uses_bundled_pricing() -> None:
    assert os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] == "True"


def test_timing_is_independent_of_legacy_toggle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("STRIX_TELEMETRY", "true")
    monkeypatch.delenv("STRIX_RUN_RECORD_TIMINGS", raising=False)
    assert "telemetry" not in Settings.model_fields
    assert not Settings().recording.run_record_timings
    monkeypatch.setenv("STRIX_RUN_RECORD_TIMINGS", "true")
    assert Settings().recording.run_record_timings
    assert get_version()
    assert not (tmp_path / ".strix" / ".seen").exists()


def test_no_analytics_or_hosted_services() -> None:
    root = Path(__file__).resolve().parents[1]
    package = root / "strix"
    assert not list((package / "telemetry").glob("*.py"))
    files = [*package.rglob("*.py"), root / "strix.spec"]
    viewer = package / "interface/viewer"
    assets = list((viewer / "static").rglob("*.js"))
    assert assets
    files.extend(assets)
    files.extend((viewer / "static").rglob("*.html"))
    files.extend((viewer / "frontend/public").rglob("*.html"))
    files.extend((viewer / "frontend/src").rglob("*.ts*"))
    for path in files:
        source = path.read_text(encoding="utf-8")
        for marker in (
            "app.strix.ai",
            "cli-identity.json",
            "platform-auth.json",
            "viewer-auth.json",
            "update-check.json",
            "strix.interface.update_check",
            "STRIX_CHECK_UPSTREAM",
            "strix.interface.cloud",
            "STRIX_APP_URL",
            "STRIX_API_TOKEN",
            "/api/auth/otp",
            "/api/feedback",
            "/api/report/send",
            "strix.telemetry",
            "posthog.com",
            "scarf.sh",
            "/api/event",
            "sendBeacon(",
            "oss_viewer",
            "X-OpenRouter-Categories",
        ):
            assert marker not in source, (path, marker)
