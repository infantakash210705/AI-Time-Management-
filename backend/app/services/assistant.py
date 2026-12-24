"""Conversational / voice command interface. Text comes from the browser's free Web Speech API (voice) or the keyboard.

Understands: add task, start/stop timer, mark done, plan my day/week, schedule a meeting, what's on today / due soon, productivity check.
"""
from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CalendarEvent, Project, Task, User, utcnow
from ..schemas import TaskIn, TimerStartIn
from . import anomaly, metrics, nlp, productivity, scheduling, taskops, timeops
from .timeutil import to_local, tz_of

HELP = ("Try: 'add task finish report by Friday 5pm high priority 2 hours', 'start timer on report', 'stop timer', "
        "'plan my week', 'schedule a meeting with Priya tomorrow for 30 minutes', 'what is on today', 'mark report done', 'how productive am I'.")


def _find_task(db: Session, user: User, phrase: str) -> Task | None:
    open_tasks = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done")).all()
    phrase = phrase.strip(" .")
    best, score = None, 0
    pt = timeops._tokens(phrase)
    for t in open_tasks:
        s = len(pt & timeops._tokens(t.title)) + (3 if phrase and phrase.lower() in t.title.lower() else 0)
        if s > score:
            best, score = t, s
    return best if score >= 1 else None


def _directory(db: Session) -> list[dict]:
    return [{"id": u.id, "full_name": u.full_name} for u in db.scalars(select(User).where(User.is_active.is_(True)))]


def handle(db: Session, user: User, text: str) -> dict:
    low = text.lower().strip()
    now = utcnow()
    tz = tz_of(user)

    if re.search(r"\b(stop|end|pause|finish)\b.*\b(timer|tracking|clock)\b|^stop$", low):
        e = timeops.stop_running(db, user)
        return {"intent": "stop_timer", "reply": f"Stopped. Logged {round(e.duration_seconds / 60)} min on '{e.description}'." if e else "No timer is running.", "data": None}

    if (m := re.search(r"\b(?:start|begin|resume)\b.*?\b(?:timer|tracking|working|work)\b(?:\s+(?:on|for))?\s*(.*)$", low)) or (m := re.search(r"\btrack (?:time )?(?:on|for)\s+(.*)$", low)):
        phrase = m.group(1).strip()
        t = _find_task(db, user, phrase) if phrase else None
        e = timeops.start_timer(db, user, t.id if t else None, phrase if not t else "", None)
        return {"intent": "start_timer", "reply": f"Timer started on '{e.description or 'untitled'}' (tagged {e.category}).", "data": {"entry_id": e.id}}

    if (m := re.search(r"^(?:mark\s+)?(?:i\s+)?(?:finished|completed|done with|complete|finish)\s+(.+)$", low)) or (m := re.search(r"^mark\s+(.+?)\s+(?:as\s+)?(?:done|complete|completed)$", low)):
        t = _find_task(db, user, m.group(1))
        if not t:
            return {"intent": "complete_task", "reply": f"I could not find an open task matching '{m.group(1)}'.", "data": None}
        from ..schemas import TaskUpdate
        taskops.update_task(db, user, t, TaskUpdate(status="done"))
        return {"intent": "complete_task", "reply": f"Marked '{t.title}' as done. Nice work.", "data": {"task_id": t.id}}

    if re.search(r"\b(schedule|set up|book|arrange|organi[sz]e|plan)\b.*\bmeeting\b|\bmeeting with\b", low):
        d = _directory(db)
        names = [u for u in d if u["id"] != user.id and re.search(rf"\b{re.escape(u['full_name'].split()[0].lower())}\b", low)]
        if not names:
            return {"intent": "schedule_meeting", "reply": "Who should attend? Say e.g. 'schedule a meeting with Priya tomorrow for 30 minutes'.", "data": None}
        dur, _ = nlp.parse_duration(low)
        due, _ = nlp.parse_due(low, now, tz)
        window_start = max(now, due.replace(hour=0, minute=0)) if due else now
        window_end = window_start + timedelta(days=1 if due else 7)
        ids = [user.id] + [n["id"] for n in names]
        slots = scheduling.find_meeting_slots(db, ids, dur or 30, window_start, window_end, 1)
        fallback = False
        if not slots and due:  # requested day is full / a day off -> nearest working slot after it
            slots = scheduling.find_meeting_slots(db, ids, dur or 30, window_start, window_start + timedelta(days=10), 1)
            fallback = bool(slots)
        if not slots:
            return {"intent": "schedule_meeting", "reply": "No common free slot found in the next days. Try a shorter meeting.", "data": None}
        from ..schemas import MeetingBookIn
        s = MeetingBookIn(title="Meeting with " + ", ".join(n["full_name"] for n in names), attendee_ids=[n["id"] for n in names], start=slots[0]["start"], end=slots[0]["end"])
        ev = scheduling.book_meeting(db, user, s.title, s.attendee_ids, s.start, s.end)
        for n in names:
            from .notifications import notify
            notify(db, n["id"], "meeting", f"Meeting invite: {ev.title}", f"{user.full_name} booked {to_local(ev.start, tz):%a %d %b %H:%M} (their local time shown on the calendar).", "/planner")
        return {"intent": "schedule_meeting", "reply": f"Booked '{ev.title}' on {to_local(ev.start, tz):%A %d %b at %H:%M} ({dur or 30} min) - the best common free slot that protects focus time." + (" (Nobody is free on the requested day, so this is the nearest slot.)" if fallback else ""), "data": {"event_id": ev.id}}

    if re.search(r"\b(plan|schedule|organi[sz]e|optimi[sz]e|auto[- ]?schedule)\b.*\b(day|week|tasks|work|everything)\b", low):
        days = 7 if "week" in low else 2 if "day" in low else 7
        r = scheduling.auto_schedule(db, user, horizon_days=days)
        extra = f" {r['at_risk_tasks']} task(s) cannot fit before their deadline." if r["at_risk_tasks"] else ""
        return {"intent": "auto_schedule", "reply": f"Planned {round(r['scheduled_minutes'] / 60, 1)} h of focus time in {len(r['scheduled_blocks'])} blocks with {r['conflicts']} conflicts.{extra}", "data": r}

    if re.search(r"\b(productiv\w*|burnout|stress\w*|procrastinat\w*|how am i doing|focus\w*)\b", low) and "start" not in low:
        scan = anomaly.scan(db, user)
        k = metrics.kpis(db, user, 7)
        w = productivity.windows(db, user)
        peak = f" Your best focus window is {w['high'][0]['start']}-{w['high'][0]['end']}." if w["high"] else ""
        return {"intent": "productivity", "reply": f"This week: {k['tracked_hours']} h tracked, {round(k['productive_ratio'] * 100)}% productive. Burnout risk {scan['burnout_risk']}/100, status '{scan['status']}'.{peak}", "data": scan}

    if re.search(r"\b(what.?s|what is|show|list|my)\b.*\b(today|agenda|schedule|calendar|due|deadline|upcoming|tomorrow)\b", low) or low in ("agenda", "today"):
        if re.search(r"\bdue|deadline|upcoming\b", low):
            ts = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done", Task.due_at.is_not(None), Task.due_at < now + timedelta(days=7)).order_by(Task.due_at).limit(6)).all()
            if not ts:
                return {"intent": "show_due", "reply": "Nothing is due in the next 7 days.", "data": []}
            return {"intent": "show_due", "reply": "Due soon: " + "; ".join(f"{t.title} ({to_local(t.due_at, tz):%a %H:%M})" for t in ts) + ".", "data": [t.id for t in ts]}
        day0 = to_local(now, tz).replace(hour=0, minute=0, second=0, microsecond=0)
        if "tomorrow" in low:
            day0 += timedelta(days=1)
        from .timeutil import local_to_utc
        lo, hi = local_to_utc(day0.replace(tzinfo=None), tz), local_to_utc((day0 + timedelta(days=1)).replace(tzinfo=None), tz)
        evs = db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.start >= lo, CalendarEvent.start < hi).order_by(CalendarEvent.start)).all()
        if not evs:
            return {"intent": "show_agenda", "reply": "Nothing scheduled. Say 'plan my day' and I will schedule your tasks.", "data": []}
        return {"intent": "show_agenda", "reply": " | ".join(f"{to_local(e.start, tz):%H:%M} {e.title}" for e in evs[:8]), "data": [e.id for e in evs]}

    if re.match(r"^(add|create|new|remind me|todo|task|i need to|i have to|please add|note)\b", low):
        projects = [{"id": p.id, "name": p.name} for p in db.scalars(select(Project))]
        p = nlp.parse_task(text, now, tz, projects, _directory(db))
        t = taskops.create_task(db, user, TaskIn(title=p["title"], due_at=p["due_at"], priority=p["priority"], estimate_minutes=p["estimate_minutes"], category=p["category"],
                                                  project_id=p["project_id"], assignee_id=p["assignee_id"]))
        bits = [f"priority {t.priority}", f"{t.estimate_minutes} min", f"category {t.category}"]
        if t.due_at:
            bits.insert(0, f"due {to_local(t.due_at, tz):%a %d %b %H:%M}")
        return {"intent": "add_task", "reply": f"Added '{t.title}' ({', '.join(bits)}).", "data": {"task_id": t.id, "parsed": {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in p.items()}}}

    return {"intent": "unknown", "reply": "I did not catch that. " + HELP, "data": None}
