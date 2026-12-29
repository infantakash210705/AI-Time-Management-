from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Notification, User
from ..schemas import NotificationOut
from ..security import RateLimiter
from ..services.notifications import send_email

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(unread_only: bool = False, limit: int = 50, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read.is_(False))
    return db.scalars(q.order_by(Notification.id.desc()).limit(min(limit, 200))).all()


@router.get("/unread-count")
def unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"count": db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read.is_(False))) or 0}


@router.post("/{nid}/read", status_code=204)
def mark_read(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    n.read = True
    db.commit()


@router.post("/read-all", status_code=204)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id).values(read=True))
    db.commit()


test_mail_limiter = RateLimiter(limit=3, window_seconds=300)


@router.post("/test-email")
def test_email(user: User = Depends(get_current_user)):
    """Sends a message to your own address so SMTP setup can be verified."""
    if not test_mail_limiter.check(str(user.id)):
        raise HTTPException(429, "Too many test e-mails. Try again in a few minutes.")
    if not send_email(user.email, "Test e-mail", "SMTP is configured correctly. Reminders will arrive at this address."):
        raise HTTPException(502, "E-mail was not sent. Check the SMTP_* settings and the server log.")
    return {"sent_to": user.email}
