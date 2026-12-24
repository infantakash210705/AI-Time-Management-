"""Historical + productivity data: per-day aggregates (DailyMetric) computed from time entries and tasks."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DailyMetric, Task, TimeEntry, User, utcnow
from . import categorizer
from .timeutil import local_to_utc, to_local, tz_of, work_days_of


def compute_daily(db: Session, user: User, start_day: date, end_day: date) -> list[DailyMetric]:
    tz = tz_of(user)
    lo = local_to_utc(datetime.combine(start_day, datetime.min.time()), tz)
    hi = local_to_utc(datetime.combine(end_day + timedelta(days=1), datetime.min.time()), tz)
    entries = db.scalars(select(TimeEntry).where(TimeEntry.user_id == user.id, TimeEntry.end.is_not(None), TimeEntry.start >= lo, TimeEntry.start < hi)).all()
    done = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.completed_at >= lo, Task.completed_at < hi)).all()
    due = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.due_at >= lo, Task.due_at < hi)).all()
    wdays = work_days_of(user)
    agg: dict[date, dict] = {}
    d = start_day
    while d <= end_day:
        agg[d] = dict(tracked=0.0, prod=0.0, dist=0.0, late=0.0, weekend=0.0, tasks=set(), foc=[], done=0, due=0)
        d += timedelta(days=1)
    for e in entries:
        loc = to_local(e.start, tz)
        a = agg.get(loc.date())
        if a is None or e.category == "Break":
            continue
        mins = e.duration_seconds / 60
        a["tracked"] += mins
        if categorizer.is_productive(e.category):
            a["prod"] += mins
        elif e.category != "Break":
            a["dist"] += mins
        if loc.hour >= 21 or loc.hour < 5:
            a["late"] += mins
        if loc.weekday() not in wdays:
            a["weekend"] += mins
        if e.task_id:
            a["tasks"].add(e.task_id)
        if e.focus_rating:
            a["foc"].append(e.focus_rating)
    for t in done:
        a = agg.get(to_local(t.completed_at, tz).date())
        if a:
            a["done"] += 1
    for t in due:
        a = agg.get(to_local(t.due_at, tz).date())
        if a:
            a["due"] += 1
    existing = {m.day: m for m in db.scalars(select(DailyMetric).where(DailyMetric.user_id == user.id, DailyMetric.day >= start_day, DailyMetric.day <= end_day))}
    out = []
    for day, a in agg.items():
        m = existing.get(day) or DailyMetric(user_id=user.id, day=day)
        m.tracked_minutes, m.productive_minutes, m.distraction_minutes = round(a["tracked"], 1), round(a["prod"], 1), round(a["dist"], 1)
        m.late_night_minutes, m.weekend_minutes = round(a["late"], 1), round(a["weekend"], 1)
        m.task_switches, m.tasks_completed, m.tasks_due = len(a["tasks"]), a["done"], a["due"]
        m.avg_focus = round(sum(a["foc"]) / len(a["foc"]), 2) if a["foc"] else None
        if m.id is None:
            db.add(m)
        out.append(m)
    db.commit()
    return out


def recent(db: Session, user: User, days: int = 28) -> list[DailyMetric]:
    today = to_local(utcnow(), tz_of(user)).date()
    return compute_daily(db, user, today - timedelta(days=days - 1), today)


def kpis(db: Session, user: User, days: int = 7) -> dict:
    ms = recent(db, user, days)
    tracked = sum(m.tracked_minutes for m in ms)
    prod = sum(m.productive_minutes for m in ms)
    foc = [m.avg_focus for m in ms if m.avg_focus]
    return {"tracked_hours": round(tracked / 60, 1), "productive_hours": round(prod / 60, 1), "productive_ratio": round(prod / tracked, 3) if tracked else 0.0,
            "avg_daily_hours": round(tracked / 60 / max(1, days), 2), "tasks_completed": sum(m.tasks_completed for m in ms),
            "avg_focus": round(sum(foc) / len(foc), 2) if foc else None, "late_night_hours": round(sum(m.late_night_minutes for m in ms) / 60, 1),
            "weekend_hours": round(sum(m.weekend_minutes for m in ms) / 60, 1), "distraction_hours": round(sum(m.distraction_minutes for m in ms) / 60, 1)}
