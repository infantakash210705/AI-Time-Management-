"""Time tracking: timer, manual entries and automatic tracking with ML categorisation + task matching."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Task, TimeEntry, User, utcnow
from ..schemas import ActivityIn
from . import categorizer

STOP = {"the", "and", "for", "with", "from", "this", "that", "your", "into", "about", "task", "work", "page"}


def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (s or "").lower()) if w not in STOP}


def resolve_category(db: Session, description: str, task: Task | None, explicit: str | None, app_name: str = "", title: str = ""):
    if explicit:
        if explicit not in categorizer.CATEGORIES:
            raise HTTPException(422, f"Unknown category. Use one of: {', '.join(categorizer.CATEGORIES)}")
        return explicit, 1.0, categorizer.is_productive(explicit)
    if task is not None and task.category not in ("Other", ""):
        return task.category, 0.95, categorizer.is_productive(task.category)
    text = " ".join(x for x in (description, app_name, title, task.title if task else "") if x)
    return categorizer.classify(text)


def finalize(e: TimeEntry) -> None:
    if e.end is not None:
        if e.end <= e.start:
            raise HTTPException(422, "End must be after start")
        if e.end - e.start > timedelta(hours=24):
            raise HTTPException(422, "An entry cannot be longer than 24 hours")
        e.duration_seconds = int((e.end - e.start).total_seconds())


def get_task(db: Session, user: User, task_id: int | None) -> Task | None:
    if task_id is None:
        return None
    t = db.get(Task, task_id)
    if t is None:
        raise HTTPException(404, "Task not found")
    return t


def running(db: Session, user_id: int) -> TimeEntry | None:
    return db.scalar(select(TimeEntry).where(TimeEntry.user_id == user_id, TimeEntry.end.is_(None)).order_by(TimeEntry.start.desc()))


def stop_running(db: Session, user: User, focus_rating: int | None = None) -> TimeEntry | None:
    e = running(db, user.id)
    if e is None:
        return None
    e.end = utcnow()
    if e.end - e.start < timedelta(seconds=1):
        e.end = e.start + timedelta(seconds=1)
    e.focus_rating = focus_rating or e.focus_rating
    finalize(e)
    db.commit()
    return e


def start_timer(db: Session, user: User, task_id: int | None, description: str, category: str | None) -> TimeEntry:
    stop_running(db, user)
    task = get_task(db, user, task_id)
    cat, conf, prod = resolve_category(db, description, task, category)
    e = TimeEntry(user_id=user.id, task_id=task_id, project_id=task.project_id if task else None, description=description or (task.title if task else ""),
                  category=cat, is_productive=prod, start=utcnow(), source="timer", confidence=conf)
    if task and task.status == "todo":
        task.status, task.started_at = "in_progress", task.started_at or utcnow()
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


def add_manual(db: Session, user: User, task_id, description, category, start, end, focus_rating) -> TimeEntry:
    task = get_task(db, user, task_id)
    cat, conf, prod = resolve_category(db, description, task, category)
    e = TimeEntry(user_id=user.id, task_id=task_id, project_id=task.project_id if task else None, description=description or (task.title if task else ""),
                  category=cat, is_productive=prod, start=start, end=end, source="manual", focus_rating=focus_rating, confidence=conf)
    finalize(e)
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


def match_task(open_tasks: list[Task], text: str) -> Task | None:
    toks, best, score = _tokens(text), None, 0
    low = text.lower()
    for t in open_tasks:
        s = len(toks & _tokens(t.title))
        if t.title.lower() in low:
            s += 3
        if s > score:
            best, score = t, s
    return best if score >= 2 else None


def ingest(db: Session, user: User, activities: list[ActivityIn]) -> dict:
    """Automatic tracking: classify each foreground-window sample, link to a task, merge neighbours."""
    open_tasks = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done")).all()
    items = []
    for a in sorted(activities, key=lambda x: x.start):
        secs = (a.end - a.start).total_seconds()
        if secs < 20 or secs > 8 * 3600:
            continue
        text = f"{a.app_name} {a.window_title}"
        task = match_task(open_tasks, text)
        cat, conf, prod = resolve_category(db, "", task, None, a.app_name, a.window_title)
        items.append({"a": a, "task": task, "cat": cat, "conf": conf, "prod": prod})
    merged: list[dict] = []
    for it in items:
        prev = merged[-1] if merged else None
        same = prev and prev["a"].app_name == it["a"].app_name and prev["cat"] == it["cat"] and (prev["task"] and prev["task"].id) == (it["task"] and it["task"].id)
        if same and (it["a"].start - prev["end"]).total_seconds() <= 120:
            prev["end"] = max(prev["end"], it["a"].end)
        else:
            merged.append({**it, "start": it["a"].start, "end": it["a"].end})
    by_cat: dict[str, float] = defaultdict(float)
    created = []
    for m in merged:
        a = m["a"]
        e = TimeEntry(user_id=user.id, task_id=m["task"].id if m["task"] else None, project_id=m["task"].project_id if m["task"] else None,
                      description=(a.window_title or a.app_name)[:400], category=m["cat"], is_productive=m["prod"], start=m["start"], end=m["end"],
                      source="auto", app_name=a.app_name[:120], window_title=a.window_title[:300], confidence=round(m["conf"], 3))
        finalize(e)
        db.add(e)
        created.append(e)
        by_cat[m["cat"]] += e.duration_seconds / 60
    db.commit()
    return {"received": len(activities), "entries_created": len(created), "minutes_by_category": {k: round(v, 1) for k, v in by_cat.items()},
            "productive_minutes": round(sum(e.duration_seconds for e in created if e.is_productive) / 60, 1),
            "linked_to_tasks": sum(1 for e in created if e.task_id)}


def training_pairs(db: Session) -> list[tuple[str, str]]:
    """Labelled data for model retraining: manual entries + any entry the user corrected."""
    rows = db.scalars(select(TimeEntry).where((TimeEntry.user_corrected.is_(True)) | (TimeEntry.source == "manual"))).all()
    return [(f"{e.description} {e.app_name} {e.window_title}".strip(), e.category) for e in rows if (e.description or e.app_name)]
