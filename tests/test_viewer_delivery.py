"""SMTP configuration and submission contracts. Never contact a real mail server."""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from strix.config import loader
from strix.interface.main import main
from strix.interface.viewer.delivery import MailConfig, mail_config


def test_delivery_page_ships_with_viewer() -> None:
    viewer = Path(__file__).resolve().parents[1] / "strix/interface/viewer"
    source = viewer / "frontend/public/delivery.html"
    assert source.read_bytes() == (viewer / "static/delivery.html").read_bytes()
    scripts = (viewer / "static/assets").glob("*.js")
    assert any("delivery.html" in script.read_text(encoding="utf-8") for script in scripts)


_BASE = {
    "host": "smtp.example.net",
    "port": 587,
    "sender": "reports@example.net",
    "report_to": "operator@example.net",
}


@pytest.mark.parametrize(
    "change",
    [
        {"host": ""},
        {"host": "https://example.net"},
        {"port": 0},
        {"port": 65536},
        {"tls": "auto"},
        {"report_to": None},
        {"feedback_to": "other@example.net\nCc: third@example.net"},
        {"report_to": "first@example.net,second@example.net"},
        {"sender": "missing-domain"},
        {"username": "only"},
        {"password": "only"},
        {"username": "user", "password": ""},
        {"unknown": "ignored"},
    ],
)
def test_invalid_mail_config(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MailConfig.model_validate({**_BASE, **change})


def test_mail_environment_replaces_whole_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cli-config.json"
    saved = {**_BASE, "username": "operator", "password": "fixture-value"}
    path.write_text(json.dumps({"env": {"STRIX_SMTP": saved}}), encoding="utf-8")
    monkeypatch.setattr(loader, "_override", path)
    monkeypatch.setattr(loader, "_cached", None)
    monkeypatch.delenv("STRIX_SMTP", raising=False)
    initial = mail_config()
    assert initial and initial.username == "operator"
    assert "fixture-value" not in repr(loader.load_settings())
    assert "smtp" not in loader.load_settings().integrations.model_dump()
    monkeypatch.setenv("STRIX_SMTP", json.dumps({**_BASE, "host": "other.example.net"}))
    loader.apply_config_override(path)
    changed = mail_config()
    assert changed and changed.host == "other.example.net"
    assert changed.password is None and changed.username is None


@pytest.mark.parametrize("value", ["", json.dumps({**_BASE, "host": "temporary.example.net"})])
@patch.dict(os.environ, clear=True)
def test_cli_isolates_mail_before_viewer_and_preserves_saved_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    path = tmp_path / "cli-config.json"
    saved = {**_BASE, "username": "operator", "password": "saved-value"}
    path.write_text(json.dumps({"env": {"STRIX_SMTP": saved}}), encoding="utf-8")
    monkeypatch.setattr(loader, "_override", None)
    monkeypatch.setattr(loader, "_cached", None)
    monkeypatch.setattr(loader, "_smtp_override", None)
    os.environ["STRIX_SMTP"] = value
    monkeypatch.setattr(sys, "argv", ["strix", "view", "--config", str(path)])

    def check_viewer(argv: list[str]) -> None:
        assert "STRIX_SMTP" not in os.environ
        assert argv == ["--config", str(path)]
        loader.apply_config_override(path)
        mail = mail_config()
        if value:
            assert mail and mail.host == "temporary.example.net" and mail.password is None
        else:
            assert mail is None
        loader.persist_current()
        assert json.loads(path.read_text(encoding="utf-8"))["env"]["STRIX_SMTP"] == saved

    monkeypatch.setattr("strix.interface.viewer.cli.run_view", check_viewer)
    with patch("strix.interface.main.setup_console_logging"):
        main()


@patch.dict(os.environ, clear=True)
def test_persistence_ignores_mail_environment_outside_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cli-config.json"
    monkeypatch.setattr(loader, "_override", path)
    monkeypatch.setattr(loader, "_cached", None)
    os.environ["STRIX_SMTP"] = json.dumps({**_BASE, "username": "user", "password": "temp"})
    os.environ["STRIX_RUN_RECORD_TIMINGS"] = "true"
    loader.persist_current()
    saved = json.loads(path.read_text(encoding="utf-8"))["env"]
    assert "STRIX_SMTP" not in saved
    assert saved["STRIX_RUN_RECORD_TIMINGS"] == "true"


def test_starttls_precedes_login_and_report_has_only_encrypted_attachment() -> None:
    config = MailConfig.model_validate({**_BASE, "username": "user", "password": "fixture-value"})
    with patch("smtplib.SMTP") as smtp:
        client = smtp.return_value.__enter__.return_value
        config.send_report("run-42", "example.net", "report.pdf", b"encrypted")
    assert [call[0] for call in client.method_calls] == ["starttls", "login", "send_message"]
    context = client.starttls.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    submission = client.send_message.call_args
    assert submission.kwargs["to_addrs"] == [_BASE["report_to"]]
    message = submission.args[0]
    assert "run-42" in message["Subject"] and "example.net" in message["Subject"]
    assert "fixture-value" not in message.as_string()
    (attachment,) = message.iter_attachments()
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_payload(decode=True) == b"encrypted"


def test_rejected_upgrade_never_logs_in_or_sends() -> None:
    config = MailConfig.model_validate({**_BASE, "username": "user", "password": "fixture-value"})
    with patch("smtplib.SMTP") as smtp:
        client = smtp.return_value.__enter__.return_value
        client.starttls.side_effect = smtplib.SMTPNotSupportedError("no TLS")
        with pytest.raises(smtplib.SMTPNotSupportedError):
            config.send_report("run", "target", "report.pdf", b"encrypted")
        client.login.assert_not_called()
        client.send_message.assert_not_called()


@pytest.mark.parametrize("tls", ["implicit", "none"])
def test_feedback_uses_only_configured_mailbox(tls: str) -> None:
    inbox = "feedback@example.net"
    config = MailConfig.model_validate({**_BASE, "tls": tls, "feedback_to": inbox})
    with patch("smtplib.SMTP_SSL") as secure, patch("smtplib.SMTP") as plain:
        config.send_feedback("Please call me")
        expected, unused = (secure, plain) if tls == "implicit" else (plain, secure)
        unused.assert_not_called()
        if tls == "implicit":
            assert secure.call_args.kwargs["context"].check_hostname
        client = expected.return_value.__enter__.return_value
        client.starttls.assert_not_called()
        client.login.assert_not_called()
        submission = client.send_message.call_args
        assert submission.kwargs["to_addrs"] == [inbox]
        message = submission.args[0]
        assert message.get_content().strip() == "Please call me"
        assert not list(message.iter_attachments())
