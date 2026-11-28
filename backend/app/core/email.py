"""Outgoing e-mail: rendering French templates and delivering them.

Two interchangeable senders implement the :class:`Mailer` protocol:

* :class:`SmtpMailer` talks to an SMTP server: Mailpit in development, a
  transactional provider in production;
* :class:`MemoryMailer` keeps messages in a list. Tests use it to assert
  on what would have been sent.

Every message has a plain-text body and an HTML alternative. Some mail
clients, and some users, read text only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Protocol

import aiosmtplib
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.core.config import Settings

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates" / "email"

_templates = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html"]),  # escape user data in HTML, not in text
    undefined=StrictUndefined,  # a missing variable is a bug, not an empty string
    keep_trailing_newline=True,
)


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str
    html: str


def render_email(template: str, *, to: str, subject: str, **context: Any) -> OutgoingEmail:
    """Render ``<template>.txt`` and ``<template>.html`` with the same context."""
    return OutgoingEmail(
        to=to,
        subject=subject,
        text=_templates.get_template(f"{template}.txt").render(**context),
        html=_templates.get_template(f"{template}.html").render(subject=subject, **context),
    )


class Mailer(Protocol):
    async def send(self, email: OutgoingEmail) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, email: OutgoingEmail) -> None:
        settings = self._settings
        message = EmailMessage()
        message["From"] = settings.mail_from
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=(
                settings.smtp_password.get_secret_value() if settings.smtp_password else None
            ),
            start_tls=settings.smtp_start_tls,
            use_tls=settings.smtp_use_tls,
            timeout=15,
        )


@dataclass
class MemoryMailer:
    outbox: list[OutgoingEmail] = field(default_factory=list)

    async def send(self, email: OutgoingEmail) -> None:
        self.outbox.append(email)


async def deliver(mailer: Mailer, email: OutgoingEmail) -> None:
    """Send ``email`` without ever raising.

    Runs as a background task, after the HTTP response has been sent, so a
    slow or failing SMTP server neither delays nor breaks the request. A
    failure is logged without the message body, which may contain a token.
    """
    try:
        await mailer.send(email)
    except Exception:
        logger.exception("E-mail delivery failed (subject=%r)", email.subject)
