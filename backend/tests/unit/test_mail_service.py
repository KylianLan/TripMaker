from __future__ import annotations

import email
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.services import mail_service


@pytest.mark.asyncio
async def test_send_verification_email_headers_and_hash_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outbox = tmp_path / "outbox"
    monkeypatch.setattr(settings, "MAIL_OUTBOX_DIR", str(outbox))
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://tripmaker.photofilter.fr/")
    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://tripmaker.photofilter.fr/")
    monkeypatch.setattr(settings, "SMTP_FROM", "TripMaker <support@photofilter.fr>")
    monkeypatch.setattr(settings, "SMTP_HOST", "")

    path = await mail_service.send_verification_email("alice@example.com", "Alice", "tok_12345678")
    assert path.exists()

    msg = email.message_from_string(path.read_text(encoding="utf-8"))
    assert msg["Date"] is not None
    assert msg["Message-ID"] is not None
    assert "@photofilter.fr>" in msg["Message-ID"]
    body = msg.get_payload(decode=True).decode("utf-8")
    assert "https://tripmaker.photofilter.fr/#/verify-email?token=tok_12345678" in body
    assert "https://tripmaker.photofilter.fr/api/v1/auth/verify-email?token=tok_12345678" in body


@pytest.mark.asyncio
async def test_send_verification_email_starttls_port_587(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_send = AsyncMock()
    monkeypatch.setattr(mail_service.aiosmtplib, "send", mock_send)
    monkeypatch.setattr(settings, "MAIL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setattr(settings, "SMTP_HOST", "ssl0.ovh.net")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USER", "support@photofilter.fr")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "dummy")
    monkeypatch.setattr(settings, "SMTP_FROM", "TripMaker <support@photofilter.fr>")
    monkeypatch.setattr(settings, "SMTP_TLS", True)

    await mail_service.send_verification_email("alice@example.com", "Alice", "tok_587")

    mock_send.assert_awaited_once()
    kwargs = mock_send.await_args.kwargs
    assert kwargs["hostname"] == "ssl0.ovh.net"
    assert kwargs["port"] == 587
    assert kwargs["use_tls"] is False
    assert kwargs["start_tls"] is True
    assert kwargs["timeout"] == 15.0


@pytest.mark.asyncio
async def test_send_verification_email_ssl_port_465(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_send = AsyncMock()
    monkeypatch.setattr(mail_service.aiosmtplib, "send", mock_send)
    monkeypatch.setattr(settings, "MAIL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setattr(settings, "SMTP_HOST", "ssl0.ovh.net")
    monkeypatch.setattr(settings, "SMTP_PORT", 465)
    monkeypatch.setattr(settings, "SMTP_USER", "support@photofilter.fr")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "dummy")
    monkeypatch.setattr(settings, "SMTP_FROM", "TripMaker <support@photofilter.fr>")
    monkeypatch.setattr(settings, "SMTP_TLS", True)

    await mail_service.send_verification_email("alice@example.com", "Alice", "tok_465")

    mock_send.assert_awaited_once()
    kwargs = mock_send.await_args.kwargs
    assert kwargs["hostname"] == "ssl0.ovh.net"
    assert kwargs["port"] == 465
    assert kwargs["use_tls"] is True
    assert kwargs["start_tls"] is False
    assert kwargs["timeout"] == 15.0
