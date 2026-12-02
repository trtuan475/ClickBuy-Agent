"""Gửi email qua SMTP. Chưa cấu hình SMTP_HOST -> chế độ thử: ghi file .eml vào data/outbox.

Chế độ thử giúp phát triển/test luồng báo giá mà không cần tài khoản email, và không gửi nhầm
email thật cho người dùng thử.
"""
from __future__ import annotations

import logging
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)


class Mailer:
    def __init__(self, host: str | None = None, outbox: Path | None = None):
        self.host = settings.smtp_host if host is None else host
        self.outbox = outbox or settings.path(settings.email_outbox_dir)

    @property
    def dry_run(self) -> bool:
        return not self.host

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> str:
        """Trả "smtp" hoặc đường dẫn file .eml (chế độ thử)."""
        msg = EmailMessage()
        msg["From"] = settings.email_from or "ClickBuy Agent <no-reply@localhost>"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")

        if self.dry_run:
            self.outbox.mkdir(parents=True, exist_ok=True)
            path = self.outbox / f"{datetime.now():%Y%m%d-%H%M%S-%f}.eml"
            path.write_bytes(bytes(msg))
            log.info("[email thử] %s -> %s (%s)", subject, to, path)
            return str(path)

        with smtplib.SMTP(self.host, settings.smtp_port, timeout=30) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        log.info("[email] %s -> %s", subject, to)
        return "smtp"
