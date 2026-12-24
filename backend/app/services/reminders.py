"""Automated reminders: deadlines (24h / 2h / overdue), meetings (15 min) and task blocks starting. Idempotent via dedupe keys."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import CalendarEvent, EventAttendee, Task, User, utcnow
from .notifications import notify
from .timeutil import to_local, tz_of


def generate_reminders(db: Session, now=None) -> int:
    now = now or utcnow()
    created = 0
    tasks = db.scalars(select(Task).where(Task.status != "done", Task.due_at.is_not(None), Task.due_at < now + timedelta(hours=24))).all()
    for t in tasks:
        u = t.assignee
        left = t.due_at - now
        loc = to_local(t.due_at, tz_of(u)).strftime("%a %d %b, %H:%M")
        if left.total_seconds() < 0:
            key = f"overdue:{t.id}:{now.date()}"
            n = notify(db, t.assignee_id, "deadline", f"Overdue: {t.title}", f"This task was due {loc} and is {t.progress}% complete.", "/tasks", key)
        elif left <= timedelta(hours=2):
            n = notify(db, t.assignee_id, "deadline", f"Due within 2 hours: {t.title}", f"Deadline {loc}. Progress {t.progress}%.", "/tasks", f"due2h:{t.id}")
        else:
            n = notify(db, t.assignee_id, "deadline", f"Due within 24 hours: {t.title}", f"Deadline {loc}. Progress {t.progress}%.", "/tasks", f"due24h:{t.id}")
        created += 1 if n else 0
    soon = db.scalars(select(CalendarEvent).where(CalendarEvent.start > now, CalendarEvent.start <= now + timedelta(minutes=15), CalendarEvent.kind.in_(["meeting", "external", "task_block"]))).all()
    for ev in soon:
        recipients = {ev.owner_id} | set(db.scalars(select(EventAttendee.user_id).where(EventAttendee.event_id == ev.id)))
        for uid in recipients:
            u = db.get(User, uid)
            if not u:
                continue
            kind = "meeting" if ev.kind != "task_block" else "task"
            label = "Starting soon" if ev.kind != "task_block" else "Time to focus"
            at = to_local(ev.start, tz_of(u)).strftime("%H:%M")
            n = notify(db, uid, kind, f"{label}: {ev.title}", f"Starts at {at}.", "/planner", f"evt:{ev.id}:{uid}", email=ev.kind != "task_block")
            created += 1 if n else 0
    return created
