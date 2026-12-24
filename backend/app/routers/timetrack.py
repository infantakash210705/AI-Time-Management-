from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import can_access_user, get_current_user
from ..models import Task, TimeEntry, User, utcnow
from ..schemas import IngestIn, NLPIn, TimeEntryIn, TimeEntryOut, TimeEntryUpdate, TimerStartIn, TimerStopIn
from ..services import categorizer, timeops

router = APIRouter(prefix="/time", tags=["time-tracking"])


def _out(db: Session, e: TimeEntry) -> TimeEntryOut:
    o = TimeEntryOut.model_validate(e)
    if e.task_id:
        t = db.get(Task, e.task_id)
        o.task_title = t.title if t else None
    if e.end is None:  # running
        o.duration_seconds = int((utcnow() - e.start).total_seconds())
    return o


@router.get("/categories")
def categories():
    return {"categories": categorizer.CATEGORIES, "non_productive": sorted(categorizer.NON_PRODUCTIVE)}


@router.post("/start", response_model=TimeEntryOut, status_code=201)
def start(body: TimerStartIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, timeops.start_timer(db, user, body.task_id, body.description, body.category))


@router.post("/stop", response_model=TimeEntryOut)
def stop(body: TimerStopIn | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = timeops.stop_running(db, user, body.focus_rating if body else None)
    if e is None:
        raise HTTPException(404, "No timer is running")
    return _out(db, e)


@router.get("/running", response_model=TimeEntryOut | None)
def get_running(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = timeops.running(db, user.id)
    return _out(db, e) if e else None


@router.get("/entries", response_model=list[TimeEntryOut])
def entries(start: datetime | None = None, end: datetime | None = None, user_id: int | None = None, limit: int = 300,
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..schemas import _to_naive_utc
    uid = user_id or user.id
    if not can_access_user(db, user, uid):
        raise HTTPException(403, "Not allowed to view this user's time entries")
    start = _to_naive_utc(start) if start else utcnow() - timedelta(days=14)
    end = _to_naive_utc(end) if end else utcnow() + timedelta(days=1)
    rows = db.scalars(select(TimeEntry).where(TimeEntry.user_id == uid, TimeEntry.start >= start, TimeEntry.start < end).order_by(TimeEntry.start.desc()).limit(min(limit, 1000))).all()
    return [_out(db, e) for e in rows]


@router.post("/entries", response_model=TimeEntryOut, status_code=201)
def add_entry(body: TimeEntryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(db, timeops.add_manual(db, user, body.task_id, body.description, body.category, body.start, body.end, body.focus_rating))


def _own(db: Session, user: User, eid: int) -> TimeEntry:
    e = db.get(TimeEntry, eid)
    if not e or (e.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Entry not found")
    return e


@router.patch("/entries/{eid}", response_model=TimeEntryOut)
def update_entry(eid: int, body: TimeEntryUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = _own(db, user, eid)
    patch = body.model_dump(exclude_unset=True)
    new_cat = patch.pop("category", None)
    if new_cat and new_cat != e.category:
        if new_cat not in categorizer.CATEGORIES:
            raise HTTPException(422, "Unknown category")
        e.category, e.is_productive, e.user_corrected = new_cat, categorizer.is_productive(new_cat), True  # correction = training feedback
    for k in ("description", "task_id", "start", "end", "focus_rating"):
        if k in patch and patch[k] is not None:
            setattr(e, k, patch[k])
    timeops.finalize(e)
    db.commit()
    return _out(db, e)


@router.delete("/entries/{eid}", status_code=204)
def delete_entry(eid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, eid))
    db.commit()


@router.post("/auto/ingest")
def ingest(body: IngestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Automatic time tracking endpoint used by tracker-agent/agent.py (and the demo simulator in the UI)."""
    return timeops.ingest(db, user, body.activities)


@router.post("/auto/classify")
def classify(body: NLPIn, user: User = Depends(get_current_user)):
    cat, conf, prod = categorizer.classify(body.text)
    return {"category": cat, "confidence": round(conf, 3), "productive": prod}
