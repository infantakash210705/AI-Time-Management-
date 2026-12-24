"""Project progress & workload balance (earned-value style) - shows how balanced delivery really is."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project, Task, TimeEntry, User, utcnow
from . import allocation


def _gini(values: list[float]) -> float:
    v = sorted(x for x in values if x >= 0)
    n, s = len(v), sum(v)
    if n < 2 or s == 0:
        return 0.0
    return sum((2 * i - n + 1) * x for i, x in enumerate(v)) / (n * s)


def project_balance(db: Session, p: Project, with_series: bool = True) -> dict:
    now = utcnow()
    tasks = db.scalars(select(Task).where(Task.project_id == p.id)).all()
    entries = db.scalars(select(TimeEntry).where(TimeEntry.project_id == p.id, TimeEntry.end.is_not(None))).all()
    total_est = sum(t.estimate_minutes for t in tasks)
    earned = sum(t.estimate_minutes * t.progress / 100 for t in tasks)
    pct = round(earned / total_est * 100, 1) if total_est else 0.0
    actual = sum(e.duration_seconds for e in entries) / 60
    planned = (p.budget_hours * 60) if p.budget_hours else total_est
    elapsed = None
    if p.start_date and p.deadline and p.deadline > p.start_date:
        elapsed = min(1.0, max(0.0, (now.date() - p.start_date).days / (p.deadline - p.start_date).days))
    spi = round((pct / 100) / elapsed, 2) if elapsed and elapsed > 0.05 else None
    health = "complete" if tasks and pct >= 99.5 else "no_data" if spi is None else "on_track" if spi >= 0.9 else "at_risk" if spi >= 0.7 else "off_track"
    cpi = round(earned / actual, 2) if actual > 30 else None  # effort efficiency: planned-effort delivered per actual minute

    members: dict[int, dict] = {}
    week_ago = now - timedelta(days=7)
    for t in tasks:
        m = members.setdefault(t.assignee_id, {"user_id": t.assignee_id, "name": t.assignee.full_name, "open_tasks": 0, "remaining_minutes": 0, "done_tasks": 0, "tracked_minutes_7d": 0})
        if t.status == "done":
            m["done_tasks"] += 1
        else:
            m["open_tasks"] += 1
            m["remaining_minutes"] += int(t.estimate_minutes * (1 - t.progress / 100))
    by_user_7d = {}
    for e in entries:
        if e.start >= week_ago:
            by_user_7d[e.user_id] = by_user_7d.get(e.user_id, 0) + e.duration_seconds / 60
    for uid, m in members.items():
        m["tracked_minutes_7d"] = int(by_user_7d.get(uid, 0))
    mem = list(members.values())
    evenness = 1 - min(1.0, _gini([m["remaining_minutes"] for m in mem])) if len(mem) > 1 else 1.0

    sched = 100 if spi is None else max(0, min(100, spi * 100))
    eff = 100 if cpi is None else max(0, 100 - abs(1 - cpi) * 100)
    score = round(0.45 * sched + 0.35 * evenness * 100 + 0.20 * eff)
    out = {"project_id": p.id, "name": p.name, "color": p.color, "status": p.status, "deadline": p.deadline.isoformat() if p.deadline else None,
           "tasks_total": len(tasks), "tasks_done": sum(t.status == "done" for t in tasks), "tasks_in_progress": sum(t.status == "in_progress" for t in tasks),
           "percent_complete": pct, "planned_hours": round(planned / 60, 1), "actual_hours": round(actual / 60, 1), "elapsed_fraction": None if elapsed is None else round(elapsed, 2),
           "schedule_performance_index": spi, "effort_efficiency": cpi, "health": health, "workload_evenness": round(evenness, 2), "balance_score": score, "members": mem}
    if with_series:
        start = datetime.combine(p.start_date, datetime.min.time()) if p.start_date else min([e.start for e in entries] + [t.created_at for t in tasks] + [now])
        series, wk = [], start - timedelta(days=start.weekday())
        end = max(now, datetime.combine(p.deadline, datetime.min.time())) if p.deadline else now
        total_weeks = max(1, int((end - wk).days / 7) + 1)
        while wk <= end and len(series) < 60:
            nxt = wk + timedelta(days=7)
            cum_act = sum(e.duration_seconds for e in entries if e.start < nxt) / 3600
            cum_done = sum(t.estimate_minutes for t in tasks if t.completed_at and t.completed_at < nxt) / 60
            idx = len(series) + 1
            series.append({"week": wk.date().isoformat(), "actual_hours": round(cum_act, 1) if wk <= now else None, "completed_scope_hours": round(cum_done, 1) if wk <= now else None,
                           "planned_hours": round(total_est / 60 * min(1, idx / total_weeks), 1)})
            wk = nxt
        out["series"] = series
    return out


def overview(db: Session, projects: list[Project], team: list[User]) -> dict:
    items = [project_balance(db, p, with_series=False) for p in projects]
    util = []
    for u in team:
        rec = allocation.recommend(db, u)
        util.append({"user_id": u.id, "name": u.full_name, "capacity_hours": round(rec["capacity_minutes"] / 60, 1), "demand_hours": round(rec["demand_minutes"] / 60, 1), "utilisation": rec["utilisation"]})
    suggestions = []
    over = sorted([x for x in util if x["utilisation"] > 1.1], key=lambda x: -x["utilisation"])
    under = sorted([x for x in util if x["utilisation"] < 0.6], key=lambda x: x["utilisation"])
    for o in over:
        if under:
            u = under[0]
            moved = round((o["demand_hours"] - o["capacity_hours"]) / 2, 1)
            suggestions.append(f"Move about {moved} h of work from {o['name']} ({round(o['utilisation'] * 100)}% loaded) to {u['name']} ({round(u['utilisation'] * 100)}% loaded).")
    ev = 1 - min(1.0, _gini([x["demand_hours"] for x in util])) if len(util) > 1 else 1.0
    overall = round(sum(i["balance_score"] for i in items) / len(items)) if items else None
    return {"projects": items, "team_utilisation": util, "team_evenness": round(ev, 2), "overall_balance_score": overall, "rebalance_suggestions": suggestions}
