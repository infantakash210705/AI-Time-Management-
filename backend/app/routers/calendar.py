from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import CalendarEvent, EventAttendee, User, utcnow
from ..schemas import AutoScheduleIn, EventIn, EventOut, EventUpdate, MeetingBookIn, MeetingSlotsIn
from ..services import ics, scheduling
from ..services.notifications import notify
from ..services.timeutil import to_local, tz_of

router = APIRouter(tags=["calendar"])


def _out(db: Session, e: CalendarEvent) -> EventOut:
    o = EventOut.model_validate(e)
    o.attendee_ids = list(db.scalars(select(EventAttendee.user_id).where(EventAttendee.event_id == e.id)))
    return o


def _mine(user_id: int):
    attended = select(EventAttendee.event_id).where(EventAttendee.user_id == user_id)
    return or_(CalendarEvent.owner_id == user_id, CalendarEvent.id.in_(attended))


@router.get("/calendar/events", response_model=list[EventOut])
def list_events(start: datetime | None = None, end: datetime | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..schemas import _to_naive_utc
    start = _to_naive_utc(start) if start else utcnow() - timedelta(days=1)
    end = _to_naive_utc(end) if end else start + timedelta(days=14)
    evs = db.scalars(select(CalendarEvent).where(_mine(user.id), CalendarEvent.start < end, CalendarEvent.end > start).order_by(CalendarEvent.start).limit(1000)).all()
    return [_out(db, e) for e in evs]


@router.post("/calendar/events", response_model=EventOut, status_code=201)
def create_event(body: EventIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.end <= body.start:
        raise HTTPException(422, "End must be after start")
    if body.kind not in ("meeting", "focus", "break", "external", "task_block"):
        raise HTTPException(422, "Invalid event kind")
    ev = CalendarEvent(owner_id=user.id, title=body.title, description=body.description, start=body.start, end=body.end, kind=body.kind, location=body.location,
                       task_id=body.task_id, source="local", fixed=body.kind != "task_block")
    db.add(ev)
    db.flush()
    for uid in {i for i in body.attendee_ids if i != user.id and db.get(User, i)}:
        db.add(EventAttendee(event_id=ev.id, user_id=uid))
        notify(db, uid, "meeting", f"Meeting invite: {ev.title}", f"{user.full_name} invited you for {ev.start:%a %d %b %H:%M} UTC.", "/planner")
    db.commit()
    return _out(db, ev)


def _own(db: Session, user: User, eid: int) -> CalendarEvent:
    e = db.get(CalendarEvent, eid)
    if not e or (e.owner_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Event not found")
    return e


@router.patch("/calendar/events/{eid}", response_model=EventOut)
def update_event(eid: int, body: EventUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = _own(db, user, eid)
    patch = body.model_dump(exclude_unset=True)
    ids = patch.pop("attendee_ids", None)
    for k, v in patch.items():
        if v is not None:
            setattr(e, k, v)
    if e.end <= e.start:
        raise HTTPException(422, "End must be after start")
    if e.kind == "task_block":  # a manually moved AI block becomes pinned
        e.fixed, e.source = True, "local"
    if ids is not None:
        db.query(EventAttendee).filter(EventAttendee.event_id == eid).delete()
        for uid in {i for i in ids if i != e.owner_id}:
            db.add(EventAttendee(event_id=eid, user_id=uid))
    db.commit()
    return _out(db, e)


@router.delete("/calendar/events/{eid}", status_code=204)
def delete_event(eid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    e = _own(db, user, eid)
    db.query(EventAttendee).filter(EventAttendee.event_id == eid).delete()
    db.delete(e)
    db.commit()


# ---------------- AI scheduling ----------------
@router.post("/schedule/auto")
def auto_schedule(body: AutoScheduleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Automatically schedule open tasks into focus blocks (conflict-free, deadline-aware, productivity-aware)."""
    return scheduling.auto_schedule(db, user, body.horizon_days, body.task_ids, body.replace)


@router.post("/schedule/rebalance")
def rebalance(body: AutoScheduleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Dynamic re-planning when workload / priorities / meetings changed."""
    return scheduling.rebalance(db, user, body.horizon_days)


@router.post("/schedule/meeting-slots")
def meeting_slots(body: MeetingSlotsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = sorted({user.id, *body.attendee_ids})
    return {"attendees": ids, "slots": scheduling.find_meeting_slots(db, ids, body.duration_minutes, body.window_start, body.window_end, body.count)}


@router.post("/schedule/meeting", response_model=EventOut, status_code=201)
def book_meeting(body: MeetingBookIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.end <= body.start:
        raise HTTPException(422, "End must be after start")
    ids = {i for i in body.attendee_ids if db.get(User, i)}
    ev = scheduling.book_meeting(db, user, body.title, list(ids), body.start, body.end, body.description, body.location)
    for uid in ids - {user.id}:
        u = db.get(User, uid)
        notify(db, uid, "meeting", f"Meeting invite: {ev.title}", f"{user.full_name} booked {to_local(ev.start, tz_of(u)):%a %d %b %H:%M}.", "/planner")
    displaced = scheduling.displaced_blocks(db, user, ev)
    out = _out(db, ev)
    return out


# ---------------- ICS (free calendar integration) ----------------
@router.get("/calendar/ics")
def export_ics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    evs = db.scalars(select(CalendarEvent).where(_mine(user.id), CalendarEvent.end > utcnow() - timedelta(days=30))).all()
    return Response(ics.export_ics(evs, f"TimeAI - {user.full_name}"), media_type="text/calendar", headers={"Content-Disposition": "attachment; filename=timeai.ics"})


@router.get("/calendar/feed/{token}.ics")
def feed(token: str, db: Session = Depends(get_db)):
    """Secret subscription URL - add it to Google Calendar / Outlook / Apple Calendar ('From URL')."""
    user = db.scalar(select(User).where(User.ics_token == token, User.is_active.is_(True)))
    if not user:
        raise HTTPException(404, "Unknown feed")
    evs = db.scalars(select(CalendarEvent).where(_mine(user.id), CalendarEvent.end > utcnow() - timedelta(days=30))).all()
    return Response(ics.export_ics(evs, f"TimeAI - {user.full_name}"), media_type="text/calendar")


@router.post("/calendar/ics/import")
async def import_ics(file: UploadFile, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > 2_000_000:
        raise HTTPException(413, "File too large (max 2 MB)")
    try:
        items = ics.parse_ics(data)
    except Exception:
        raise HTTPException(422, "Not a valid .ics file")
    n = 0
    for it in items:
        ext = f"ics:{it['uid']}" if it["uid"] else None
        ev = db.scalar(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.external_id == ext)) if ext else None
        if ev is None:
            ev = CalendarEvent(owner_id=user.id, kind="external", source="ics", external_id=ext, fixed=True, title="", start=it["start"], end=it["end"])
            db.add(ev)
        ev.title, ev.start, ev.end, ev.location, ev.description = it["title"][:300], it["start"], it["end"], it["location"][:200], it["description"][:2000]
        n += 1
    db.commit()
    return {"imported": n}
