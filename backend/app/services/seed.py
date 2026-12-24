"""Demo data: 8 weeks of realistic history for 4 personas so every AI feature has something to learn from.

 Arjun   - healthy, peak focus late morning            Priya  - burning out (long days, nights, weekends) in the last 2 weeks
 Karthik - procrastinating (distractions, unstarted)   Divya  - new joiner with very little history
Login for every demo account: Demo@1234
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (CalendarEvent, EventAttendee, Project, ProjectMember, Task, TimeEntry, User, utcnow)
from ..security import hash_password
from . import anomaly, categorizer, productivity, reminders
from .timeutil import local_to_utc

PASSWORD = "Demo@1234"
TITLES = {
    "Development": ["Implement login API", "Fix pagination bug", "Refactor auth module", "Build notification service", "Add unit tests for billing", "Optimise slow SQL query", "Integrate payment gateway"],
    "Data & Analytics": ["Clean customer dataset", "Build KPI dashboard", "Train churn model", "Analyse funnel drop-off"],
    "Documentation": ["Write API documentation", "Update onboarding guide", "Draft release notes", "Prepare technical spec"],
    "Design": ["Design settings screen", "Create landing page mockups", "Review design system tokens"],
    "Planning": ["Sprint planning prep", "Roadmap review", "Estimate backlog items"],
    "Research": ["Evaluate caching options", "Research accessibility tooling", "Compare hosting providers"],
    "Communication": ["Reply to client queries", "Prepare stakeholder update"],
    "Learning": ["Complete React course module", "Study Docker networking"],
    "Admin": ["Submit expense report", "Update timesheet"],
}
APP = {"Development": "Code", "Design": "Figma", "Documentation": "Word", "Meetings": "Zoom", "Communication": "Slack", "Planning": "Jira", "Research": "Chrome",
       "Learning": "Chrome", "Data & Analytics": "Jupyter", "Admin": "Chrome", "Social Media": "Chrome", "Entertainment": "Chrome", "Break": "Idle"}

PERSONAS = {
    "arjun": {"w": {"Development": 40, "Documentation": 10, "Meetings": 10, "Communication": 12, "Planning": 8, "Research": 8, "Data & Analytics": 5, "Social Media": 4, "Entertainment": 3}, "hours": (5.0, 7.0), "ratio": 1.25},
    "priya": {"w": {"Development": 35, "Data & Analytics": 15, "Documentation": 10, "Meetings": 12, "Communication": 10, "Planning": 8, "Research": 6, "Social Media": 2}, "hours": (6.0, 7.5), "ratio": 1.5},
    "karthik": {"w": {"Development": 20, "Documentation": 8, "Communication": 10, "Meetings": 8, "Social Media": 22, "Entertainment": 17, "Learning": 5, "Research": 5}, "hours": (3.5, 5.0), "ratio": 1.6},
    "divya": {"w": {"Learning": 30, "Documentation": 20, "Communication": 20, "Development": 20, "Planning": 10}, "hours": (3.0, 4.5), "ratio": 1.1},
}


def _rating(rng: random.Random, hour: float, fatigue: float = 0.0) -> int:
    v = productivity.prior(hour) + rng.gauss(0, 0.12) - fatigue
    return int(min(5, max(1, round(1 + 4 * min(1, max(0, v))))))


def _close(t: Task, when, key: str, rng: random.Random) -> None:
    """Finish a historical task; due dates encode each persona's habits (karthik finishes at the last minute or late)."""
    t.status, t.progress, t.completed_at = "done", 100, when
    if rng.random() < 0.12:
        t.due_at = None
    elif key == "karthik":
        t.due_at = when + timedelta(hours=rng.choice([-30, -12, 2, 4, 6, 9]))
    else:
        t.due_at = when + timedelta(hours=rng.randint(20, 140))


def _mk_user(db: Session, email: str, name: str, role: str, tz: str, manager_id=None, title="", **kw) -> User:
    u = User(email=email, full_name=name, hashed_password=hash_password(PASSWORD), role=role, manager_id=manager_id, timezone=tz, job_title=title, department="Engineering", **kw)
    db.add(u)
    db.flush()
    return u


def seed_demo(db: Session, days: int = 56, tz: str = "UTC", rng_seed: int = 7) -> dict:
    if db.scalar(select(User.id).limit(1)):
        return {"seeded": False}
    rng = random.Random(rng_seed)
    zone = ZoneInfo(tz)
    now = utcnow()
    today_local = now.replace(tzinfo=timezone.utc).astimezone(zone).date()

    admin = _mk_user(db, "admin@timeai.dev", "Alex Admin", "admin", tz, title="System administrator")
    maya = _mk_user(db, "maya@timeai.dev", "Maya Manager", "manager", tz, title="Engineering manager")
    users = {n: _mk_user(db, f"{n}@timeai.dev", full, "employee", tz, maya.id, job, daily_hours_target=target)
             for n, full, job, target in (("arjun", "Arjun Rao", "Full-stack developer", 6.0), ("priya", "Priya Nair", "Data engineer", 6.0),
                                          ("karthik", "Karthik Iyer", "Backend developer", 6.0), ("divya", "Divya Menon", "Junior developer", 5.0))}
    projs = []
    for name, desc, start_off, end_off, budget, color in (("Website Revamp", "Redesign of the public website", -42, 21, 220, "#0B5D5B"), ("Mobile App v2", "Second major release of the mobile app", -35, 14, 300, "#C2571A"),
                                                           ("Data Platform", "Central analytics platform", -21, 42, 260, "#3B5BA5")):
        p = Project(name=name, description=desc, owner_id=maya.id, start_date=today_local + timedelta(days=start_off), deadline=today_local + timedelta(days=end_off), budget_hours=budget, color=color)
        db.add(p)
        projs.append(p)
    db.flush()
    for p in projs:
        for u in users.values():
            db.add(ProjectMember(project_id=p.id, user_id=u.id))
    cat_proj = {"Development": [0, 1, 1, 2], "Documentation": [0, 2], "Design": [0], "Data & Analytics": [2], "Planning": [1], "Research": [2, 1], "Communication": [0, 1, 2], "Learning": [2], "Admin": [0]}

    for key, u in users.items():
        cfg = PERSONAS[key]
        cats, wts = list(cfg["w"].keys()), list(cfg["w"].values())
        active: dict = {}
        first_day = days if key != "divya" else 6
        for back in range(first_day, 0, -1):
            day = today_local - timedelta(days=back)
            weekend = day.weekday() >= 5
            recent = back <= 14
            burnout = key == "priya" and recent
            if weekend and not (burnout and rng.random() < 0.9):
                continue
            if not weekend and rng.random() < 0.06:
                continue  # leave / sick day
            lo, hi = cfg["hours"]
            target_min = rng.uniform(lo, hi) * 60
            windows = [(9.1, 12.9), (14.0, 17.9)]
            if burnout:
                target_min = rng.uniform(9.8, 11.6) * 60 if not weekend else rng.uniform(3, 4.2) * 60
                windows = [(8.5, 13.0), (14.0, 19.0), (21.0, 24.4)] if not weekend else [(10.0, 14.5)]
            if key == "karthik" and back <= 10:
                wts = [w * (1.6 if c in ("Social Media", "Entertainment") else 1) for c, w in zip(cats, cfg["w"].values())]
            spent, ses = 0.0, 0
            for ws, we in windows:
                cur = ws + rng.uniform(0, 0.25)
                while cur < we - 0.4 and spent < target_min:
                    length = rng.uniform(35, 110)
                    length = min(length, (we - cur) * 60)
                    cat = rng.choices(cats, wts)[0]
                    start_local = datetime.combine(day, datetime.min.time()) + timedelta(hours=cur)
                    start_utc = local_to_utc(start_local, zone)
                    end_utc = start_utc + timedelta(minutes=length)
                    productive = categorizer.is_productive(cat)
                    fatigue = 0.0
                    if burnout:
                        fatigue = 0.12 + (0.25 if cur >= 21 else 0) + (0.05 if cur >= 17 else 0)
                    rating = _rating(rng, cur, fatigue) if productive and rng.random() < 0.85 else None
                    sample = rng.choice(categorizer.SEED[cat])
                    src = rng.choices(["timer", "auto", "manual"], [55, 30, 15])[0]
                    task = None
                    if productive and cat in TITLES:
                        st = active.get(cat)
                        if st is not None and st["actual"] >= st["target"]:
                            _close(st["task"], start_utc, key, rng)
                            db.add(st["task"])
                            st = None
                        if st is None:
                            actual = rng.randint(120, 520)
                            est = max(30, int(round(actual / (cfg["ratio"] * rng.uniform(0.9, 1.1)) / 15)) * 15)
                            pidx = rng.choice(cat_proj.get(cat, [0]))
                            t_new = Task(title=rng.choice(TITLES[cat]), project_id=projs[pidx].id, creator_id=maya.id, assignee_id=u.id, priority=rng.choice([1, 2, 2, 3, 4]),
                                         estimate_minutes=est, category=cat, created_at=start_utc - timedelta(days=rng.randint(1, 6)), due_at=None, started_at=start_utc)
                            db.add(t_new)
                            db.flush()
                            st = active[cat] = {"task": t_new, "actual": 0, "target": actual}
                        task = st["task"]
                        st["actual"] += length
                    db.add(TimeEntry(user_id=u.id, task_id=task.id if task else None, project_id=task.project_id if task else None, description=(task.title if task else sample)[:200], category=cat,
                                     is_productive=productive, start=start_utc, end=end_utc, duration_seconds=int(length * 60), source=src, focus_rating=rating,
                                     app_name=APP[cat] if src == "auto" else "", window_title=sample if src == "auto" else "", confidence=0.9 if src == "auto" else None))
                    spent += length
                    ses += 1
                    cur += (length + rng.uniform(5, 18)) / 60
        for st in active.values():  # whatever is still active counts as finished yesterday
            _close(st["task"], now - timedelta(days=rng.randint(1, 3)), key, rng)
        db.flush()

    # ---------- open work (shapes the AI recommendations / alerts) ----------
    def open_task(owner, title, cat, prio, est, due_h, prog=0, proj=0, created_days_ago=3):
        t = Task(title=title, project_id=projs[proj].id, creator_id=maya.id, assignee_id=owner.id, priority=prio, estimate_minutes=est, category=cat, progress=prog,
                 status="in_progress" if prog else "todo", due_at=now + timedelta(hours=due_h) if due_h is not None else None, created_at=now - timedelta(days=created_days_ago))
        db.add(t)

    a, p, k, d = users["arjun"], users["priya"], users["karthik"], users["divya"]
    for title, cat, pr, est, due, prog, pj in (("Build reporting module", "Development", 3, 240, 52, 30, 0), ("Review API contracts", "Documentation", 2, 90, 30, 0, 0), ("Prepare sprint demo", "Planning", 3, 120, 76, 10, 1),
                                               ("Investigate slow dashboard", "Research", 2, 150, 120, 0, 2), ("Update test suite", "Development", 2, 180, 168, 0, 1), ("Weekly status email", "Communication", 1, 30, 26, 0, 0)):
        open_task(a, title, cat, pr, est, due, prog, pj, created_days_ago=1)
    for title, cat, pr, est, due, prog, pj in (("Migrate ETL pipelines", "Data & Analytics", 4, 480, 30, 20, 2), ("Fix data quality alerts", "Data & Analytics", 4, 240, 20, 0, 2), ("Prepare quarterly metrics", "Documentation", 3, 240, 40, 0, 2),
                                               ("Mobile analytics events", "Development", 3, 300, 48, 0, 1), ("Review model drift report", "Research", 3, 120, 55, 0, 2), ("Onboard new analyst", "Planning", 2, 120, 60, 0, 2),
                                               ("Cost optimisation proposal", "Documentation", 3, 180, 72, 0, 2), ("Pipeline runbook", "Documentation", 2, 150, 96, 0, 2), ("API rate-limit design", "Development", 3, 240, 100, 0, 1)):
        open_task(p, title, cat, pr, est, due, prog, pj, created_days_ago=1)
    for title, cat, pr, est, due, prog, pj, ago in (("Payment webhook handler", "Development", 4, 240, 30, 0, 1, 9), ("Fix login session bug", "Development", 3, 120, 40, 0, 1, 8), ("Write migration guide", "Documentation", 2, 120, 55, 0, 0, 10),
                                                    ("Refactor order service", "Development", 2, 300, -20, 0, 1, 12), ("Update API docs", "Documentation", 2, 90, -40, 0, 0, 14), ("Add caching layer", "Development", 3, 240, -8, 0, 2, 12), ("Code review backlog", "Development", 2, 120, 150, 0, 1, 4)):
        open_task(k, title, cat, pr, est, due, prog, pj, created_days_ago=ago)
    for title, cat, pr, est, due, prog, pj in (("Learn project codebase", "Learning", 2, 240, 96, 25, 0), ("Fix small UI bugs", "Development", 2, 120, 72, 0, 0), ("Write first feature docs", "Documentation", 1, 90, 140, 0, 0)):
        open_task(d, title, cat, pr, est, due, prog, pj, created_days_ago=1)

    # ---------- meetings ----------
    team = [a, p, k, d]
    for off in range(0, 8):
        day = today_local + timedelta(days=off)
        if day.weekday() >= 5:
            continue
        s = local_to_utc(datetime.combine(day, datetime.min.time()) + timedelta(hours=9.5), zone)
        if s <= now:
            continue
        ev = CalendarEvent(owner_id=maya.id, title="Daily stand-up", start=s, end=s + timedelta(minutes=15), kind="meeting", fixed=True)
        db.add(ev)
        db.flush()
        for u in team:
            db.add(EventAttendee(event_id=ev.id, user_id=u.id))
        if day.weekday() == 2:
            s2 = local_to_utc(datetime.combine(day, datetime.min.time()) + timedelta(hours=15), zone)
            ev2 = CalendarEvent(owner_id=maya.id, title="Weekly team sync", start=s2, end=s2 + timedelta(hours=1), kind="meeting", fixed=True, location="Meeting room 2")
            db.add(ev2)
            db.flush()
            for u in team:
                db.add(EventAttendee(event_id=ev2.id, user_id=u.id))
    db.commit()

    # initial reminders + alerts so the notification bell is populated
    reminders.generate_reminders(db, now)
    for u in [maya, *team]:
        anomaly.scan(db, u, notify_users=True)
    return {"seeded": True, "users": len(team) + 2, "projects": len(projs), "password": PASSWORD, "days": days}
