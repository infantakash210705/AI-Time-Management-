from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

import jwt

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import User
from ..security import decode_token
from ..services import google
import secrets

router = APIRouter(prefix="/integrations", tags=["integrations"])


class PublicCal(BaseModel):
    calendar_id: str


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return {"ics_feed_path": f"/api/calendar/feed/{user.ics_token}.ics", "google": google.status(user),
            "email_configured": bool(settings.smtp_host)}


@router.post("/ics/rotate")
def rotate(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.ics_token = secrets.token_urlsafe(24)
    db.commit()
    return {"ics_feed_path": f"/api/calendar/feed/{user.ics_token}.ics"}


@router.get("/google/auth-url")
def auth_url(user: User = Depends(get_current_user)):
    try:
        return {"url": google.auth_url(user)}
    except google.GoogleError as e:
        raise HTTPException(400, str(e))


@router.get("/google/callback", include_in_schema=False)
def callback(code: str = "", state: str = "", db: Session = Depends(get_db)):
    try:
        uid = int(decode_token(state, purpose="google_state")["sub"])
        user = db.get(User, uid)
        google.exchange_code(db, user, code)
    except (jwt.PyJWTError, ValueError, google.GoogleError, AttributeError):
        return RedirectResponse(f"{settings.frontend_url}/settings?google=error")
    return RedirectResponse(f"{settings.frontend_url}/settings?google=connected")


@router.post("/google/sync")
def sync(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return {**google.push(db, user), **google.pull(db, user)}
    except google.GoogleError as e:
        raise HTTPException(400, str(e))


@router.post("/google/import-public")
def import_public(body: PublicCal, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return google.import_public(db, user, body.calendar_id.strip())
    except google.GoogleError as e:
        raise HTTPException(400, str(e))


@router.delete("/google")
def disconnect(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    google.disconnect(db, user)
    return {"connected": False}
