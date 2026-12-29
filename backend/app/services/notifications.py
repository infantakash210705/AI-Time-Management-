"""In-app notifications (+ optional e-mail through any SMTP server, e.g. the bundled Mailpit)."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Notification, User

log = logging.getLogger("timeai.notify")


def send_email(to: str, subject: str, body: str) -> bool:
    if not settings.smtp_host:
        return False
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, f"[TimeAI] {subject}"
        msg.set_content(body)
        ssl_port = settings.smtp_port == 465
        ctx = ssl.create_default_context()
        if ssl_port:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=ctx) as s:
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
                if settings.smtp_user:
                    s.ehlo()
                    s.starttls(context=ctx)
                    s.ehlo()
                    s.login(settings.smtp_user, settings.smtp_password)
                s.send_message(msg)
        return True
    except Exception as exc:  # never break the request because mail failed
        log.warning("email failed: %s", exc)
        return False


def notify(db: Session, user_id: int, kind: str, title: str, body: str = "", link: str = "", dedupe_key: str | None = None, email: bool = True) -> Notification | None:
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.user_id == user_id, Notification.dedupe_key == dedupe_key)):
        return None
    n = Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link, dedupe_key=dedupe_key)
    db.add(n)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    if email:
        u = db.get(User, user_id)
        if u and u.email_notifications:
            # Avoid bounce spam from synthetic seeded @timeai.dev accounts on external SMTP servers (still delivered to local Mailpit).
            is_local_sink = settings.smtp_host in ("", "mailpit", "localhost", "127.0.0.1")
            if u.email.lower().endswith("@timeai.dev") and not is_local_sink:
                log.info("skipping external email to synthetic demo account: %s", u.email)
            else:
                send_email(u.email, title, body or title)
    return n
