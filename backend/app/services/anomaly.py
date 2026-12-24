"""Anomaly detection for procrastination, burnout, overload and disengagement.

Two complementary detectors:
  * explainable rules over daily metrics (long days, late-night / weekend work, unstarted tasks near deadline,
    distraction share, deadline-bunching, activity drop) -> human readable alerts with evidence;
  * an IsolationForest (scikit-learn) over the user's own daily history that flags statistically unusual days.
Alerts go to the user and - for warnings/critical - to their manager.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Task, User, utcnow
from . import metrics
from .notifications import notify
from .timeutil import to_local, tz_of, work_days_of

FEATURES = ["tracked_minutes", "late_night_minutes", "task_switches", "distraction_minutes", "weekend_minutes", "tasks_completed"]


def _alert(kind: str, severity: str, title: str, message: str, evidence: dict) -> dict:
    return {"type": kind, "severity": severity, "title": title, "message": message, "evidence": evidence}


def statistical_outliers(ms) -> list[dict]:
    rows = [m for m in ms if m.tracked_minutes > 0]
    if len(rows) < 14:
        return []
    X = np.array([[getattr(m, f) or 0 for f in FEATURES] for m in rows], dtype=float)
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-6
    Z = (X - mu) / sd
    iso = IsolationForest(n_estimators=120, contamination=0.1, random_state=0).fit(Z)
    flags = iso.predict(Z)
    out = []
    recent_cut = rows[-1].day - timedelta(days=6)
    for m, f, z in zip(rows, flags, Z):
        if f == -1 and m.day >= recent_cut and float(np.max(np.abs(z))) >= 2.2:
            j = int(np.argmax(np.abs(z)))
            out.append({"day": m.day.isoformat(), "driver": FEATURES[j], "z": round(float(z[j]), 2), "value": round(float(getattr(m, FEATURES[j]) or 0), 1)})
    return out[:3]


def scan(db: Session, user: User, notify_users: bool = False) -> dict:
    now = utcnow()
    ms_all = metrics.recent(db, user, 43)
    ms = ms_all[:-1]  # exclude today (still in progress)
    wd = work_days_of(user)
    last7 = ms[-7:]
    base = [m for m in ms[:-7] if m.tracked_minutes > 0 or m.day.weekday() in wd]
    target = user.daily_hours_target * 60
    alerts: list[dict] = []

    tracked7 = sum(m.tracked_minutes for m in last7)
    late7 = sum(m.late_night_minutes for m in last7)
    weekend14 = sum(m.weekend_minutes for m in ms[-14:])
    dist7 = sum(m.distraction_minutes for m in last7)
    long_days = [m for m in last7 if m.tracked_minutes > max(target + 180, 540)]
    days7 = [m for m in last7 if m.tracked_minutes > 0 or m.day.weekday() in wd]
    avg7 = tracked7 / max(1, len(days7))  # average over working (or worked) days
    base_avg = (sum(m.tracked_minutes for m in base) / len(base)) if base else 0

    # ---- burnout ----
    if len(long_days) >= 3:
        sev = "critical" if len(long_days) >= 5 else "warning"
        alerts.append(_alert("burnout", sev, "Sustained long working days", f"{len(long_days)} of the last 7 days exceeded {round(max(target + 180, 540) / 60, 1)} hours of tracked work.",
                             {"long_days": len(long_days), "avg_daily_hours": round(avg7 / 60, 1), "target_hours": user.daily_hours_target}))
    if tracked7 > 0 and late7 >= 180 and late7 / tracked7 > 0.15:
        alerts.append(_alert("burnout", "warning", "Frequent late-night work", f"{round(late7 / 60, 1)} h worked between 21:00 and 05:00 this week ({round(late7 / tracked7 * 100)}% of tracked time).",
                             {"late_night_hours": round(late7 / 60, 1)}))
    if weekend14 >= 360:
        alerts.append(_alert("burnout", "warning", "Working on days off", f"{round(weekend14 / 60, 1)} h tracked on non-working days in the last 2 weeks.", {"weekend_hours": round(weekend14 / 60, 1)}))
    if base_avg > 0 and avg7 > 1.35 * base_avg and avg7 > target:
        alerts.append(_alert("overload", "warning", "Workload spike", f"Daily hours are {round(avg7 / base_avg * 100 - 100)}% above your usual baseline.",
                             {"avg_daily_hours": round(avg7 / 60, 1), "baseline_hours": round(base_avg / 60, 1)}))

    # ---- procrastination ----
    open_tasks = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done")).all()
    unstarted = [t for t in open_tasks if t.due_at and now < t.due_at < now + timedelta(hours=72) and t.progress == 0 and
                 (now - t.created_at).total_seconds() >= 0.6 * max(1.0, (t.due_at - t.created_at).total_seconds())]
    overdue = [t for t in open_tasks if t.due_at and t.due_at < now]
    if len(unstarted) >= 2 or (unstarted and overdue):
        alerts.append(_alert("procrastination", "warning", "Tasks near deadline not started", f"{len(unstarted)} task(s) due within 72 h have no progress yet.",
                             {"tasks": [t.title for t in unstarted][:5]}))
    if len(overdue) >= 3:
        alerts.append(_alert("procrastination", "warning", "Overdue backlog", f"{len(overdue)} tasks are overdue.", {"tasks": [t.title for t in overdue][:5]}))
    if tracked7 >= 240 and dist7 / tracked7 > 0.30:
        alerts.append(_alert("procrastination", "warning", "High distraction share", f"{round(dist7 / tracked7 * 100)}% of tracked time went to social media / entertainment.",
                             {"distraction_hours": round(dist7 / 60, 1)}))
    since = now - timedelta(days=28)
    finished = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status == "done", Task.completed_at >= since, Task.due_at.is_not(None))).all()
    last_minute = [t for t in finished if timedelta(0) <= (t.due_at - t.completed_at) <= timedelta(hours=12) or (t.completed_at > t.due_at)]
    if len(finished) >= 4 and len(last_minute) / len(finished) >= 0.6:
        alerts.append(_alert("procrastination", "info", "Deadline-driven pattern", f"{len(last_minute)} of {len(finished)} recent tasks were finished at the last minute.", {"share": round(len(last_minute) / len(finished), 2)}))
    if base_avg >= 180 and avg7 < 0.5 * base_avg:
        alerts.append(_alert("disengagement", "info", "Activity drop", "Tracked time fell by more than half compared with your baseline.", {"avg_daily_hours": round(avg7 / 60, 1), "baseline_hours": round(base_avg / 60, 1)}))

    outliers = statistical_outliers(ms)
    for o in outliers:
        alerts.append(_alert("statistical", "info", f"Unusual day: {o['day']}", f"{o['driver'].replace('_', ' ')} deviated strongly from your normal pattern (z={o['z']}).", o))

    # ---- scores ----
    burnout = (35 * min(1, max(0, (avg7 - target) / 240)) + 25 * min(1, (late7 / tracked7) / 0.3 if tracked7 else 0) +
               20 * min(1, weekend14 / 600) + 20 * min(1, len(long_days) / 5))
    procr = (40 * min(1, (dist7 / tracked7) / 0.4 if tracked7 else 0) + 30 * min(1, len(unstarted) / 3) + 20 * min(1, len(overdue) / 3) +
             10 * (1 if any(a["title"] == "Deadline-driven pattern" for a in alerts) else 0))
    sev_rank = {"info": 0, "warning": 1, "critical": 2}
    worst = max((sev_rank[a["severity"]] for a in alerts if a["type"] != "statistical"), default=-1)
    status = "at_risk" if worst >= 1 else "watch" if worst >= 0 else "healthy"

    if notify_users:
        week = now.isocalendar()
        for a in alerts:
            if a["type"] == "statistical":
                continue
            key = f"alert:{a['type']}:{a['title']}:{week[0]}-{week[1]}"
            n = notify(db, user.id, "alert", a["title"], a["message"], "/insights", key)
            if n and a["severity"] in ("warning", "critical") and user.manager_id:
                notify(db, user.manager_id, "alert", f"{user.full_name}: {a['title']}", a["message"], "/team", f"mgr:{user.id}:{key}")
    return {"alerts": alerts, "burnout_risk": round(min(100, burnout)), "procrastination_risk": round(min(100, procr)), "status": status,
            "data_days": len([m for m in ms if m.tracked_minutes > 0]), "model": "rules+isolation_forest"}
