"""Time-allocation optimisation: learn how long the user *really* needs, then distribute scarce capacity."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CalendarEvent, Project, Task, TimeEntry, User, utcnow
from .timeutil import merge, subtract, work_windows

PRIORITY_WEIGHT = {1: 1.0, 2: 2.0, 3: 4.0, 4: 7.0}


def tracked_minutes_by_task(db: Session, task_ids: list[int]) -> dict[int, int]:
    if not task_ids:
        return {}
    rows = db.execute(select(TimeEntry.task_id, func.sum(TimeEntry.duration_seconds)).where(TimeEntry.task_id.in_(task_ids)).group_by(TimeEntry.task_id)).all()
    return {tid: int((s or 0) / 60) for tid, s in rows}


def estimate_ratios(db: Session, user: User) -> dict:
    """actual/estimated minutes on the user's completed tasks, per category (planning-fallacy correction)."""
    done = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status == "done", Task.completed_at.is_not(None)).order_by(Task.completed_at.desc()).limit(150)).all()
    tracked = tracked_minutes_by_task(db, [t.id for t in done])
    per_cat: dict[str, list[float]] = defaultdict(list)
    allr: list[float] = []
    for t in done:
        act = tracked.get(t.id, 0)
        if act >= 10 and t.estimate_minutes > 0:
            r = act / t.estimate_minutes
            per_cat[t.category].append(r)
            allr.append(r)
    clip = lambda x: float(min(2.0, max(0.6, x)))
    overall = clip(sum(allr) / len(allr)) if len(allr) >= 3 else 1.0
    cats = {c: clip(sum(v) / len(v)) for c, v in per_cat.items() if len(v) >= 3}
    return {"overall": round(overall, 2), "by_category": {c: round(r, 2) for c, r in cats.items()}, "samples": len(allr)}


def adjusted_remaining(task: Task, ratios: dict, tracked: int = 0) -> int:
    """Remaining effort in minutes, corrected by historical accuracy and rounded up to 15 min."""
    ratio = ratios["by_category"].get(task.category, ratios["overall"])
    remaining = task.estimate_minutes * ratio * (1 - task.progress / 100)
    remaining = max(15.0, remaining)
    return int(-(-remaining // 15) * 15)


def weekly_capacity_minutes(db: Session, user: User, horizon_days: int = 7) -> int:
    now = utcnow()
    wins = work_windows(user, now, now + timedelta(days=horizon_days))
    fixed = [(e.start, e.end) for e in db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.fixed.is_(True), CalendarEvent.end > now, CalendarEvent.start < now + timedelta(days=horizon_days)))]
    free = subtract(wins, merge(fixed))
    raw = sum((e - s).total_seconds() / 60 for s, e in free)
    cap = user.daily_hours_target * 60 * len([1 for _ in {s.date() for s, _ in wins}])
    return int(min(raw, cap * 1.1))


def deadline_feasibility(db: Session, user: User, items: list[dict], now) -> list[dict]:
    """Earliest-deadline-first check against real free capacity (working hours - meetings, daily cap). Returns tasks that cannot finish in time."""
    horizon = now + timedelta(days=21)
    wins = work_windows(user, now, horizon)
    fixed = [(e.start, e.end) for e in db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.fixed.is_(True), CalendarEvent.end > now, CalendarEvent.start < horizon))]
    free = subtract(wins, merge(fixed))
    from .timeutil import to_local, tz_of
    tz = tz_of(user)
    cap_day = user.daily_hours_target * 60 * 1.25
    used: dict = {}
    timeline: list[tuple] = []  # (segment_end, usable_minutes)
    for s, e in free:
        d = to_local(s, tz).date()
        usable = max(0.0, min((e - s).total_seconds() / 60, cap_day - used.get(d, 0.0)))
        used[d] = used.get(d, 0.0) + usable
        timeline.append((s, e, usable))

    def capacity_before(t) -> float:
        total = 0.0
        for s, e, u in timeline:
            if e <= t:
                total += u
            elif s < t:
                total += u * ((t - s).total_seconds() / max(1.0, (e - s).total_seconds()))
        return total

    late, cum = [], 0.0
    for it in sorted((i for i in items if i["task"].due_at), key=lambda i: i["task"].due_at):
        cum += it["remaining"]
        cap = capacity_before(it["task"].due_at) if it["task"].due_at > now else 0.0
        if cum > cap:
            late.append({"task_id": it["task"].id, "title": it["task"].title, "due_at": it["task"].due_at.isoformat(timespec="seconds") + "Z", "shortfall_minutes": int(cum - cap)})
            cum = cap  # do not double count: assume the shortfall is resolved (deferred) and keep checking the rest
    return late


def urgency(task: Task, remaining: int, now) -> float:
    """Higher = more pressing. Combines priority with deadline pressure (work needed / time left)."""
    w = PRIORITY_WEIGHT[task.priority]
    if task.due_at is None:
        return w
    left = max(60.0, (task.due_at - now).total_seconds() / 60)
    # only ~1/3 of wall-clock time is available for work -> pressure ratio
    pressure = min(6.0, remaining / (left / 3))
    overdue_bonus = 3.0 if task.due_at < now else 0.0
    return w * (1 + pressure) + overdue_bonus


def recommend(db: Session, user: User) -> dict:
    now = utcnow()
    ratios = estimate_ratios(db, user)
    tasks = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done")).all()
    tracked = tracked_minutes_by_task(db, [t.id for t in tasks])
    items = []
    for t in tasks:
        rem = adjusted_remaining(t, ratios, tracked.get(t.id, 0))
        items.append({"task": t, "remaining": rem, "urgency": urgency(t, rem, now)})
    items.sort(key=lambda x: -x["urgency"])
    capacity = weekly_capacity_minutes(db, user)
    left = capacity
    plan, deferred = [], []
    for it in items:
        t, rem = it["task"], it["remaining"]
        give = min(rem, max(0, left))
        left -= give
        row = {"task_id": t.id, "title": t.title, "project_id": t.project_id, "priority": t.priority, "category": t.category,
               "estimated_minutes": t.estimate_minutes, "adjusted_minutes": rem,
               "allocated_minutes": give, "urgency": round(it["urgency"], 2),
               "due_at": t.due_at.isoformat(timespec="seconds") + "Z" if t.due_at else None}
        (plan if give > 0 else deferred).append(row)
    names = {p.id: p.name for p in db.scalars(select(Project))}
    by_project: dict[str, int] = defaultdict(int)
    for r in plan:
        by_project[names.get(r["project_id"], "No project")] += r["allocated_minutes"]
    demand = sum(i["remaining"] for i in items)
    at_risk = deadline_feasibility(db, user, items, now)
    msgs = []
    if at_risk:
        short = round(sum(a["shortfall_minutes"] for a in at_risk) / 60, 1)
        msgs.append(f"{len(at_risk)} task(s) cannot all be finished before their deadlines (about {short} h short). Re-negotiate deadlines or delegate.")
    if demand > capacity:
        msgs.append(f"Workload is {round(demand / max(capacity, 1) * 100)}% of this week's capacity. Lowest-urgency tasks were deferred - consider renegotiating deadlines.")
    if ratios["samples"] >= 3 and abs(ratios["overall"] - 1) > 0.15:
        direction = "longer" if ratios["overall"] > 1 else "less time"
        msgs.append(f"Historically your tasks take {ratios['overall']}x the estimate ({direction}); schedules use the corrected figures.")
    return {"capacity_minutes": capacity, "demand_minutes": demand, "utilisation": round(demand / max(capacity, 1), 2), "estimate_ratios": ratios,
            "allocation": plan, "deferred": deferred, "by_project_minutes": dict(by_project), "at_risk": at_risk, "messages": msgs}
