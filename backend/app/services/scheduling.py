"""AI scheduling engine.

Task scheduling is a constraint-based, score-driven heuristic:
  1. tasks are ranked by urgency (priority x deadline pressure, allocation.py) and their effort is corrected with
     the user's historical estimate accuracy;
  2. each task is split into focus blocks (user preference) and every block is placed in the free slot that maximises
     a score = predicted productivity at that time (hard work -> peak hours, light work -> troughs) + earliness
     + continuity, while respecting working hours, lunch, meetings, buffers and a daily load cap (burnout guard);
  3. blocks are never placed after the deadline; what cannot fit is reported as at-risk (no silent overbooking).
Meetings are placed with `find_meeting_slots` which intersects every attendee's availability and prefers slots that
protect everyone's high-productivity focus time.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from ..models import CalendarEvent, EventAttendee, Task, User, utcnow
from . import allocation, productivity
from .timeutil import Interval, ceil_to, intersect, merge, overlaps, subtract, to_local, tz_of, work_windows

GRID = 15
BUFFER = 10


def busy_intervals(db: Session, user_id: int, start: datetime, end: datetime, exclude_ids: set[int] | None = None) -> list[Interval]:
    attended = select(EventAttendee.event_id).where(EventAttendee.user_id == user_id)
    q = select(CalendarEvent).where(CalendarEvent.start < end, CalendarEvent.end > start,
                                    or_(CalendarEvent.owner_id == user_id, CalendarEvent.id.in_(attended)))
    return [(e.start, e.end) for e in db.scalars(q) if not exclude_ids or e.id not in exclude_ids]


def _is_hard(task: Task, minutes: int) -> bool:
    return task.priority >= 3 or minutes >= 90 or task.category in ("Development", "Data & Analytics", "Design", "Research", "Documentation")


def auto_schedule(db: Session, user: User, horizon_days: int = 7, task_ids: list[int] | None = None, replace: bool = True,
                  now: datetime | None = None) -> dict:
    now = ceil_to(now or utcnow(), GRID)
    horizon_end = now + timedelta(days=horizon_days)
    tz = tz_of(user)
    q = select(Task).where(Task.assignee_id == user.id, Task.status != "done")
    if task_ids:
        q = q.where(Task.id.in_(task_ids))
    tasks = db.scalars(q).all()
    ids = [t.id for t in tasks]

    removed = 0
    if replace and ids:
        res = db.execute(delete(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.kind == "task_block", CalendarEvent.source == "ai",
                                                     CalendarEvent.task_id.in_(ids), CalendarEvent.start >= now))
        removed = res.rowcount or 0
        db.flush()

    ctx = productivity.get_context(db, user)
    memo: dict = {}

    def sc(hour: int, dow: int, cat: str) -> float:  # memoised model score (hour-level resolution)
        k = (hour, dow, cat)
        if k not in memo:
            memo[k] = ctx.score(hour + 0.5, dow, cat)
        return memo[k]

    ratios = allocation.estimate_ratios(db, user)
    tracked = allocation.tracked_minutes_by_task(db, ids)
    busy = busy_intervals(db, user.id, now, horizon_end)
    free = subtract(work_windows(user, now, horizon_end), busy)

    ranked = sorted(tasks, key=lambda t: -allocation.urgency(t, allocation.adjusted_remaining(t, ratios), now))
    day_load: dict = defaultdict(int)
    for s, e in busy:  # meetings already consume the daily load budget
        day_load[to_local(s, tz).date()] += int((e - s).total_seconds() / 60)
    cap_min = int(user.daily_hours_target * 60 * 1.25)
    chunk = max(25, min(120, user.focus_block_minutes))

    created: list[CalendarEvent] = []
    unscheduled, per_task_scheduled = [], {}
    for t in ranked:
        need = allocation.adjusted_remaining(t, ratios, tracked.get(t.id, 0))
        limit = min(t.due_at, horizon_end) if t.due_at else horizon_end
        if t.due_at and t.due_at <= now:
            limit = horizon_end  # overdue: schedule ASAP, flagged as at risk
        hard = _is_hard(t, need)
        last_end: datetime | None = None
        placed = 0
        while need > 0:
            size = min(chunk, need)
            if need - size < GRID * 2:
                size = need

            def search(sz: int):
                best_local = None
                for fs, fe in free:
                    start = ceil_to(fs, GRID)
                    while start + timedelta(minutes=sz) <= min(fe, limit):
                        end = start + timedelta(minutes=sz)
                        loc = to_local(start, tz)
                        if day_load[loc.date()] + sz > cap_min:
                            start += timedelta(minutes=GRID * 4)
                            continue
                        hrs = [sc(to_local(start + timedelta(minutes=m), tz).hour, loc.weekday(), t.category) for m in range(0, sz, 30)]
                        p = sum(hrs) / len(hrs)
                        p_term = p if hard else 0.25 + 0.5 * (1 - p)
                        span = max(1.0, (limit - now).total_seconds())
                        early = 1 - (start - now).total_seconds() / span
                        score = p_term * 0.55 + early * (0.32 if t.priority >= 3 else 0.2)
                        if last_end is not None and start == last_end + timedelta(minutes=BUFFER):
                            score += 0.04
                        if best_local is None or score > best_local[0]:
                            best_local = (score, start, end, p)
                        start += timedelta(minutes=GRID)
                return best_local

            best = search(size)
            while best is None and size > 25:  # fragmented day: split the chunk into smaller pieces instead of giving up
                size = max(25, ((size // 2) + GRID - 1) // GRID * GRID)
                best = search(size)
            if best is None:
                unscheduled.append({"task_id": t.id, "title": t.title, "minutes": need, "due_at": t.due_at.isoformat(timespec="seconds") + "Z" if t.due_at else None,
                                    "reason": "No free capacity before the deadline" if t.due_at else "No free capacity in the horizon"})
                break
            _, s, e, p = best
            ev = CalendarEvent(owner_id=user.id, title=f"Focus: {t.title}", description=f"Auto-scheduled block (predicted productivity {round(p * 100)}%)",
                               start=s, end=e, kind="task_block", task_id=t.id, source="ai", fixed=False)
            db.add(ev)
            created.append(ev)
            blocked = (s - timedelta(minutes=BUFFER), e + timedelta(minutes=BUFFER))
            free = subtract(free, [blocked])
            day_load[to_local(s, tz).date()] += size
            need -= size
            placed += size
            last_end = e
        per_task_scheduled[t.id] = placed
    db.commit()

    # self-check: the optimiser must never create conflicts
    conflicts = 0
    evs = sorted(created, key=lambda x: x.start)
    for a, b in zip(evs, evs[1:]):
        if overlaps((a.start, a.end), (b.start, b.end)):
            conflicts += 1
    for ev in evs:
        conflicts += sum(1 for b in busy if overlaps((ev.start, ev.end), b))
    mins = sum(int((e.end - e.start).total_seconds() / 60) for e in created)
    peak_align = 0.0
    if created:
        peak_align = sum(sc(to_local(e.start, tz).hour, to_local(e.start, tz).weekday(), "") * ((e.end - e.start).total_seconds() / 60) for e in created) / max(mins, 1)
    return {
        "scheduled_blocks": [{"id": e.id, "task_id": e.task_id, "title": e.title, "start": e.start.isoformat(timespec="seconds") + "Z", "end": e.end.isoformat(timespec="seconds") + "Z"} for e in evs],
        "scheduled_minutes": mins, "replaced_blocks": removed, "unscheduled": unscheduled, "at_risk_tasks": len(unscheduled),
        "conflicts": conflicts, "avg_predicted_productivity": round(peak_align, 3), "model": ctx.model_type,
        "daily_cap_minutes": cap_min, "horizon_days": horizon_days,
    }


def find_meeting_slots(db: Session, attendee_ids: list[int], duration: int, start: datetime | None = None, end: datetime | None = None, count: int = 5) -> list[dict]:
    now = ceil_to(utcnow(), GRID)
    start = max(start or now, now)
    end = end or start + timedelta(days=7)
    users = [db.get(User, i) for i in attendee_ids]
    users = [u for u in users if u]
    if not users:
        return []
    common: list[Interval] | None = None
    ctxs = {}
    for u in users:
        free = subtract(work_windows(u, start, end), busy_intervals(db, u.id, start, end))
        common = free if common is None else intersect(common, free)
        ctxs[u.id] = productivity.get_context(db, u)
    cands = []
    dur = timedelta(minutes=duration)
    for fs, fe in common or []:
        s = ceil_to(fs, GRID)
        while s + dur <= fe:
            # protect focus time: prefer slots that are LOW-productivity for attendees
            loads = []
            for u in users:
                loc = to_local(s, tz_of(u))
                loads.append(ctxs[u.id].score(loc.hour + 0.5, loc.weekday()))
            focus_cost = sum(loads) / len(loads)
            early = 1 - (s - start).total_seconds() / max(1.0, (end - start).total_seconds())
            neat = 0.08 if s.minute in (0, 30) else 0.0
            cands.append({"start": s, "end": s + dur, "score": round((1 - focus_cost) * 0.55 + early * 0.37 + neat, 4), "focus_cost": round(focus_cost, 3)})
            s += timedelta(minutes=GRID)
    # spread suggestions across days: best slot per day first
    cands.sort(key=lambda c: -c["score"])
    picked, seen_days = [], set()
    for c in cands:
        if c["start"].date() not in seen_days:
            picked.append(c)
            seen_days.add(c["start"].date())
    for c in cands:
        if len(picked) >= count:
            break
        if c not in picked and all(not overlaps((c["start"], c["end"]), (p["start"], p["end"])) for p in picked):
            picked.append(c)
    picked = sorted(picked[:count], key=lambda c: c["start"])
    return [{"start": c["start"].isoformat(timespec="seconds") + "Z", "end": c["end"].isoformat(timespec="seconds") + "Z", "score": c["score"],
             "attendees_free": len(users), "focus_cost": c["focus_cost"]} for c in picked]


def book_meeting(db: Session, organizer: User, title: str, attendee_ids: list[int], start: datetime, end: datetime, description: str = "", location: str = "") -> CalendarEvent:
    ev = CalendarEvent(owner_id=organizer.id, title=title, description=description, start=start, end=end, kind="meeting", source="local", fixed=True, location=location)
    db.add(ev)
    db.flush()
    for uid in {i for i in attendee_ids if i != organizer.id}:
        db.add(EventAttendee(event_id=ev.id, user_id=uid, status="invited"))
    db.commit()
    return ev


def displaced_blocks(db: Session, user: User, ev: CalendarEvent) -> int:
    """Number of the user's AI task blocks that collide with a (new/moved) fixed event."""
    q = select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.kind == "task_block", CalendarEvent.source == "ai",
                                    CalendarEvent.start < ev.end, CalendarEvent.end > ev.start)
    return len(db.scalars(q).all())


def rebalance(db: Session, user: User, horizon_days: int = 7) -> dict:
    """Dynamic adjustment: rebuild the future plan from current workload, priorities and meetings."""
    result = auto_schedule(db, user, horizon_days=horizon_days, replace=True)
    rec = allocation.recommend(db, user)
    result["workload"] = {"capacity_minutes": rec["capacity_minutes"], "demand_minutes": rec["demand_minutes"], "utilisation": rec["utilisation"], "messages": rec["messages"], "at_risk": rec["at_risk"]}
    return result
