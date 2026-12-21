"""Operator-initiated mail for the local viewer. No relay or account service."""

from __future__ import annotations

import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate
from ipaddress import ip_address
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from strix.config import load_settings


class MailConfig(BaseModel):
    """One explicit SMTP connection with server-side destinations only."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)

    host: str = Field(max_length=253)
    port: int = Field(ge=1, le=65535)
    tls: Literal["starttls", "implicit", "none"] = "starttls"
    username: str | None = Field(default=None, repr=False)
    password: SecretStr | None = Field(default=None, repr=False, exclude=True)
    sender: str
    report_to: str | None = None
    feedback_to: str | None = None

    @field_validator("host")
    @classmethod
    def validate_host(cls, host: str) -> str:
        try:
            ip_address(host)
        except ValueError:
            if not all(
                re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
                for label in host.removesuffix(".").split(".")
            ):
                raise ValueError("Expected an SMTP hostname or IP address") from None
        return host

    @field_validator("sender", "report_to", "feedback_to")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        if value is not None:
            local, _, domain = value.partition("@")
            atom = r"[A-Za-z0-9!#$%&'*+/=?^_{}|~-]+"
            if (
                len(value) > 254
                or len(local) > 64
                or not re.fullmatch(rf"{atom}(?:\.{atom})*", local)
                or ":" in domain
                or domain.endswith(".")
            ):
                raise ValueError("Expected one bare email address")
            cls.validate_host(domain)
        return value

    @model_validator(mode="after")
    def check_delivery(self) -> Self:
        if not (self.report_to or self.feedback_to):
            raise ValueError("Configure a report or feedback recipient")
        if (self.username is None) != (self.password is None):
            raise ValueError("Supply both SMTP credentials or neither")
        if self.username is not None and (
            not self.username.strip()
            or not self.username.isprintable()
            or not self.username.isascii()
            or not self.password
            or not self.password.get_secret_value().isascii()
            or not self.password.get_secret_value().isprintable()
        ):
            raise ValueError("Invalid SMTP credentials")
        return self

    def _send(self, recipient: str, message: EmailMessage) -> None:
        message["From"] = self.sender
        message["To"] = recipient
        message["Date"] = formatdate(usegmt=True)
        client: smtplib.SMTP
        if self.tls == "implicit":
            client = smtplib.SMTP_SSL(
                self.host, self.port, timeout=20, context=ssl.create_default_context()
            )
        else:
            client = smtplib.SMTP(self.host, self.port, timeout=20)
        with client:
            if self.tls == "starttls":
                client.starttls(context=ssl.create_default_context())
            if self.username is not None and self.password is not None:
                client.login(self.username, self.password.get_secret_value())
            client.send_message(message, from_addr=self.sender, to_addrs=[recipient])

    def send_report(self, run: str, target: str, filename: str, encrypted: bytes) -> None:
        if not self.report_to:
            raise ValueError("Report delivery disabled")
        # Keep the run and target on one subject line. Only config sets recipients.
        name = " ".join(run.split())
        destination = " ".join(target.split())
        message = EmailMessage()
        message["Subject"] = f"Strix report | {name} | {destination}"
        message.set_content(
            f"Run: {name}\nTarget: {destination}\n\n"
            "The PDF is encrypted. The password is shown separately in the viewer.",
            cte="quoted-printable",
        )
        message.add_attachment(encrypted, maintype="application", subtype="pdf", filename=filename)
        self._send(self.report_to, message)

    def send_feedback(self, text: str) -> None:
        if not self.feedback_to:
            raise ValueError("Feedback disabled")
        message = EmailMessage()
        message["Subject"] = "Strix viewer feedback"
        message.set_content(text, cte="quoted-printable")
        self._send(self.feedback_to, message)


def mail_config() -> MailConfig | None:
    raw = load_settings().integrations.smtp
    if raw is None or raw == "":
        return None
    if isinstance(raw, str):
        return MailConfig.model_validate_json(raw)
    return MailConfig.model_validate(raw)
