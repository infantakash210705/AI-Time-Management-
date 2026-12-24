import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import audit, get_current_user, team_ids
from ..models import (CalendarEvent, DailyMetric, EventAttendee, Notification, ProjectMember, Task, TimeEntry, User)
from ..schemas import UserBrief, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/directory", response_model=list[UserBrief])
def directory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Minimal directory (name only) so people can pick attendees / assignees."""
    return db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)).all()


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(user, k, v)
    db.commit()
    return user


@router.get("/team", response_model=list[UserOut])
def team(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "employee":
        raise HTTPException(403, "Managers and admins only")
    ids = [i for i in team_ids(db, user) if i != user.id]
    return db.scalars(select(User).where(User.id.in_(ids)).order_by(User.full_name)).all()


@router.get("/me/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Data portability (GDPR art. 20): everything stored about the user as JSON."""
    def rows(model, col):
        return [{c.name: (getattr(r, c.name).isoformat() if hasattr(getattr(r, c.name), "isoformat") else getattr(r, c.name)) for c in model.__table__.columns}
                for r in db.scalars(select(model).where(col == user.id))]
    profile = {c.name: getattr(user, c.name) for c in User.__table__.columns if c.name not in ("hashed_password", "google_refresh_token", "ics_token")}
    profile["created_at"] = user.created_at.isoformat()
    return {"profile": profile, "tasks": rows(Task, Task.assignee_id), "time_entries": rows(TimeEntry, TimeEntry.user_id), "calendar_events": rows(CalendarEvent, CalendarEvent.owner_id),
            "daily_metrics": rows(DailyMetric, DailyMetric.user_id), "notifications": rows(Notification, Notification.user_id)}


@router.delete("/me", status_code=204)
def delete_me(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Right to erasure (GDPR art. 17): deletes the account and personal data."""
    if user.role == "admin" and (db.scalar(select(User.id).where(User.role == "admin", User.id != user.id, User.is_active.is_(True)).limit(1)) is None):
        raise HTTPException(400, "You are the only admin - promote someone else first")
    uid = user.id
    own_tasks = [t for t in db.scalars(select(Task.id).where(Task.assignee_id == uid))]
    db.execute(delete(TimeEntry).where(TimeEntry.user_id == uid))
    db.execute(delete(DailyMetric).where(DailyMetric.user_id == uid))
    db.execute(delete(Notification).where(Notification.user_id == uid))
    db.execute(delete(EventAttendee).where(EventAttendee.user_id == uid))
    db.execute(delete(CalendarEvent).where(CalendarEvent.owner_id == uid))
    db.execute(delete(ProjectMember).where(ProjectMember.user_id == uid))
    db.execute(delete(Task).where(Task.id.in_(own_tasks)))
    db.execute(update(Task).where(Task.creator_id == uid).values(creator_id=_fallback(db, uid)))
    db.execute(update(User).where(User.manager_id == uid).values(manager_id=None))
    audit(db, None, "account_deleted", f"user {uid}", request.client.host if request.client else "")
    db.delete(user)
    db.commit()


def _fallback(db: Session, uid: int) -> int:
    return db.scalar(select(User.id).where(User.role == "admin", User.id != uid).limit(1)) or uid
