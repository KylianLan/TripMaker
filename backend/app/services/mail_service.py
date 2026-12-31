from __future__ import annotations

import logging
import re
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from pathlib import Path

import aiosmtplib

from app.core.config import settings
from app.core.security import utc_now

logger = logging.getLogger(__name__)


def _safe_filename(email: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_.-]+", "_", email)
    ts = utc_now().strftime("%Y%m%dT%H%M%SZ")
    return f"{ts}_{clean}.eml"


async def send_verification_email(to_email: str, user_name: str, raw_token: str) -> Path:
    """Always write verification email to MAIL_OUTBOX_DIR; also send SMTP if configured."""
    verify_url_api = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/api/v1/auth/verify-email?token={raw_token}"
    verify_url_front = f"{settings.FRONTEND_URL.rstrip('/')}/#/verify-email?token={raw_token}"

    subject = "TripMaker — Validez votre adresse e-mail"
    body = (
        f"Bonjour {user_name},\n\n"
        f"Bienvenue sur TripMaker !\n"
        f"Pour activer votre compte, cliquez sur le lien ci-dessous :\n"
        f"{verify_url_front}\n\n"
        f"Lien direct API (si navigateur sans client web) :\n"
        f"{verify_url_api}\n\n"
        f"Jeton de vérification : {raw_token}\n\n"
        f"Ce lien expire dans 48 heures.\n"
        f"L'équipe TripMaker\n"
    )

    _, from_addr = parseaddr(settings.SMTP_FROM)
    from_domain = from_addr.split("@", 1)[1] if "@" in from_addr else None

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=from_domain) if from_domain else make_msgid()
    msg.set_content(body, cte="8bit")

    outbox_dir = Path(settings.MAIL_OUTBOX_DIR)
    outbox_dir.mkdir(parents=True, exist_ok=True)
    outbox_path = outbox_dir / _safe_filename(to_email)
    outbox_path.write_text(msg.as_string(), encoding="utf-8")
    logger.info("Verification email written to outbox: %s (token=%s)", outbox_path, raw_token[:8] + "...")

    if settings.SMTP_HOST:
        use_tls = settings.SMTP_PORT == 465
        start_tls = settings.SMTP_TLS and not use_tls
        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER or None,
                password=settings.SMTP_PASSWORD or None,
                use_tls=use_tls,
                start_tls=start_tls,
                timeout=15.0,
            )
            logger.info("Verification email sent via SMTP to %s", to_email)
        except Exception as exc:
            logger.warning("SMTP send failed for %s (email saved in outbox): %s", to_email, exc)

    return outbox_path
