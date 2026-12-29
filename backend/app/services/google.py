"""Optional Google Calendar integration (free Google Calendar API).

* GOOGLE_API_KEY            -> read PUBLIC calendars (import_public).  An API key alone cannot write.
* GOOGLE_CLIENT_ID/SECRET   -> OAuth2 two-way sync with the user's own calendar (push AI blocks/meetings, pull events).
Everything works without Google: the default integration is the ICS feed in ics.py.
NOTE: this module has not been exercised against live Google servers in the build environment (no credentials there).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import CalendarEvent, User, utcnow
from ..security import create_token, decrypt, encrypt

log = logging.getLogger("timeai.google")
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar.events"


class GoogleError(Exception):
    pass


def redirect_uri() -> str:
    return f"{settings.public_backend_url}/api/integrations/google/callback"


def status(user: User) -> dict:
    return {"api_key_configured": bool(settings.google_api_key), "oauth_configured": bool(settings.google_client_id and settings.google_client_secret),
            "connected": bool(user.google_refresh_token), "redirect_uri": redirect_uri()}


def auth_url(user: User) -> str:
    if not (settings.google_client_id and settings.google_client_secret):
        raise GoogleError("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env (free: Google Cloud Console > OAuth client).")
    q = {"client_id": settings.google_client_id, "redirect_uri": redirect_uri(), "response_type": "code", "scope": SCOPE, "access_type": "offline",
         "prompt": "consent", "state": create_token(user.id, 15, purpose="google_state")}
    return f"{AUTH}?{urlencode(q)}"


def exchange_code(db: Session, user: User, code: str) -> None:
    r = httpx.post(TOKEN, data={"code": code, "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
                                "redirect_uri": redirect_uri(), "grant_type": "authorization_code"}, timeout=15)
    if r.status_code != 200 or "refresh_token" not in r.json():
        raise GoogleError(f"Google token exchange failed: {r.text[:200]}")
    user.google_refresh_token = encrypt(r.json()["refresh_token"])  # encrypted at rest
    db.commit()


def _access_token(user: User) -> str:
    refresh = decrypt(user.google_refresh_token or "")
    if not refresh:
        raise GoogleError("Google account is not connected")
    r = httpx.post(TOKEN, data={"client_id": settings.google_client_id, "client_secret": settings.google_client_secret, "refresh_token": refresh, "grant_type": "refresh_token"}, timeout=15)
    if r.status_code != 200:
        raise GoogleError(f"Could not refresh Google token: {r.text[:200]}")
    return r.json()["access_token"]


def disconnect(db: Session, user: User) -> None:
    user.google_refresh_token = None
    db.commit()


def _rfc(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat()


def push(db: Session, user: User, days: int = 14) -> dict:
    tok = _access_token(user)
    now = utcnow()
    evs = db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.kind.in_(["meeting", "task_block"]), CalendarEvent.external_id.is_(None),
                                                 CalendarEvent.source.in_(["local", "ai"]), CalendarEvent.start >= now, CalendarEvent.start < now + timedelta(days=days))).all()
    pushed = 0
    for e in evs:
        body = {"summary": e.title, "description": e.description, "location": e.location, "start": {"dateTime": _rfc(e.start)}, "end": {"dateTime": _rfc(e.end)},
                "extendedProperties": {"private": {"timeai": "1"}}}
        r = httpx.post(f"{API}/calendars/primary/events", json=body, headers={"Authorization": f"Bearer {tok}"}, timeout=15)
        if r.status_code in (200, 201):
            e.external_id = "google:" + r.json()["id"]
            pushed += 1
    db.commit()
    return {"pushed": pushed}


def _parse_g(item: dict):
    s, e = item.get("start", {}), item.get("end", {})
    def one(x):
        if "dateTime" in x:
            return datetime.fromisoformat(x["dateTime"].replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
        if "date" in x:
            return datetime.fromisoformat(x["date"])
        return None
    a, b = one(s), one(e)
    return (a, b) if a and b and b > a else (None, None)


def _upsert(db: Session, user: User, items: list[dict]) -> int:
    n = 0
    for it in items:
        if it.get("status") == "cancelled":  # deleted in Google: remove our imported copy
            gone = db.scalar(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.source == "google", CalendarEvent.external_id == "google:" + it["id"]))
            if gone:
                db.delete(gone)
            continue
        if it.get("extendedProperties", {}).get("private", {}).get("timeai") == "1":
            continue
        a, b = _parse_g(it)
        if not a:
            continue
        ext = "google:" + it["id"]
        ev = db.scalar(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.external_id == ext))
        if ev is None:
            ev = CalendarEvent(owner_id=user.id, kind="external", source="google", external_id=ext, fixed=True, title="", start=a, end=b)
            db.add(ev)
        ev.title, ev.start, ev.end = it.get("summary", "Busy")[:300], a, b
        ev.location, ev.description = (it.get("location") or "")[:200], (it.get("description") or "")[:2000]
        n += 1
    db.commit()
    return n


def pull(db: Session, user: User, days: int = 30) -> dict:
    tok = _access_token(user)
    now = utcnow()
    r = httpx.get(f"{API}/calendars/primary/events", params={"timeMin": _rfc(now - timedelta(days=1)), "timeMax": _rfc(now + timedelta(days=days)), "singleEvents": "true", "orderBy": "startTime", "maxResults": 250, "showDeleted": "true"},
                  headers={"Authorization": f"Bearer {tok}"}, timeout=20)
    if r.status_code != 200:
        raise GoogleError(f"Google returned {r.status_code}: {r.text[:200]}")
    return {"imported": _upsert(db, user, r.json().get("items", []))}


def import_public(db: Session, user: User, calendar_id: str, days: int = 30) -> dict:
    if not settings.google_api_key:
        raise GoogleError("Set GOOGLE_API_KEY in .env to import public Google calendars.")
    now = utcnow()
    r = httpx.get(f"{API}/calendars/{calendar_id}/events", params={"key": settings.google_api_key, "timeMin": _rfc(now), "timeMax": _rfc(now + timedelta(days=days)),
                                                                   "singleEvents": "true", "orderBy": "startTime", "maxResults": 250}, timeout=20)
    if r.status_code != 200:
        raise GoogleError(f"Google returned {r.status_code}: {r.text[:200]} (the calendar must be public)")
    return {"imported": _upsert(db, user, r.json().get("items", []))}


def sync_all(db: Session) -> int:
    """Background two-way sync for every connected user. One failing account never stops the others."""
    if not (settings.google_client_id and settings.google_client_secret):
        return 0
    done = 0
    for user in db.scalars(select(User).where(User.is_active.is_(True), User.google_refresh_token.is_not(None))).all():
        try:
            push(db, user)
            pull(db, user)
            done += 1
        except (GoogleError, httpx.HTTPError) as exc:
            db.rollback()
            log.warning("google sync failed for user %s: %s", user.id, exc)
    return done
