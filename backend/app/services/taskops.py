"""Shared task business rules (used by the REST routers and the NLP assistant)."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..deps import team_ids
from ..models import Project, ProjectMember, Task, User, utcnow
from ..schemas import TaskIn, TaskOut, TaskUpdate
from . import allocation, categorizer
from .notifications import notify


def can_assign(db: Session, actor: User, target_id: int) -> bool:
    return actor.id == target_id or actor.role == "admin" or (actor.role == "manager" and target_id in team_ids(db, actor))


def visible_filter(db: Session, user: User):
    if user.role == "admin":
        return None
    member_projects = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    owned = select(Project.id).where(Project.owner_id == user.id)
    conds = [Task.assignee_id == user.id, Task.creator_id == user.id, Task.project_id.in_(member_projects), Task.project_id.in_(owned)]
    if user.role == "manager":
        conds.append(Task.assignee_id.in_(team_ids(db, user) or [-1]))
    return or_(*conds)


def can_view(db: Session, user: User, task: Task) -> bool:
    f = visible_filter(db, user)
    if f is None:
        return True
    return db.scalar(select(Task.id).where(Task.id == task.id, f)) is not None


def can_edit(db: Session, user: User, task: Task) -> bool:
    return user.role == "admin" or user.id in (task.assignee_id, task.creator_id) or (user.role == "manager" and task.assignee_id in team_ids(db, user))


def serialize(t: Task, tracked: dict[int, int] | None = None) -> TaskOut:
    now = utcnow()
    out = TaskOut.model_validate(t)
    out.assignee_name = t.assignee.full_name if t.assignee else ""
    out.project_name = t.project.name if t.project else None
    out.tracked_minutes = (tracked or {}).get(t.id, 0)
    out.overdue = bool(t.due_at and t.status != "done" and t.due_at < now)
    return out


def serialize_many(db: Session, tasks: list[Task]) -> list[TaskOut]:
    tr = allocation.tracked_minutes_by_task(db, [t.id for t in tasks])
    return [serialize(t, tr) for t in tasks]


def create_task(db: Session, actor: User, data: TaskIn) -> Task:
    assignee_id = data.assignee_id or actor.id
    if not can_assign(db, actor, assignee_id):
        raise HTTPException(403, "You can only assign tasks to yourself (managers: to their team members)")
    if not db.get(User, assignee_id):
        raise HTTPException(404, "Assignee not found")
    if data.project_id and not db.get(Project, data.project_id):
        raise HTTPException(404, "Project not found")
    category = data.category
    if not category:  # NLP/ML auto-tagging
        category, _, _ = categorizer.classify(f"{data.title} {data.description}")
    t = Task(title=data.title.strip(), description=data.description, project_id=data.project_id, creator_id=actor.id, assignee_id=assignee_id,
             priority=data.priority, due_at=data.due_at, estimate_minutes=data.estimate_minutes, category=category, tags=data.tags)
    db.add(t)
    db.commit()
    db.refresh(t)
    if assignee_id != actor.id:
        notify(db, assignee_id, "task", f"New task assigned: {t.title}", f"{actor.full_name} assigned you a task" + (f" due {t.due_at:%d %b %H:%M} UTC." if t.due_at else "."), "/tasks")
    return t


def update_task(db: Session, actor: User, t: Task, data: TaskUpdate) -> Task:
    if not can_edit(db, actor, t):
        raise HTTPException(403, "Not allowed to edit this task")
    patch = data.model_dump(exclude_unset=True)
    old_assignee = t.assignee_id
    changed = []
    if "assignee_id" in patch and patch["assignee_id"] and patch["assignee_id"] != t.assignee_id:
        if not can_assign(db, actor, patch["assignee_id"]):
            raise HTTPException(403, "Not allowed to assign to that user")
        t.assignee_id = patch.pop("assignee_id")
        changed.append("assignee")
    patch.pop("assignee_id", None)
    clear_due = patch.pop("clear_due", False)
    for field in ("title", "description", "project_id", "priority", "estimate_minutes", "category", "tags", "due_at"):
        if field in patch and patch[field] is not None and getattr(t, field) != patch[field]:
            setattr(t, field, patch[field])
            changed.append(field)
    if clear_due and t.due_at is not None:
        t.due_at, changed = None, changed + ["due_at"]
    if "progress" in patch and patch["progress"] is not None:
        t.progress = patch["progress"]
        if t.progress >= 100:
            patch["status"] = "done"
        elif t.progress > 0 and t.status == "todo":
            patch["status"] = "in_progress"
    if "status" in patch and patch["status"]:
        t.status = patch["status"]
        if t.status == "done":
            t.progress, t.completed_at = 100, t.completed_at or utcnow()
        else:
            t.completed_at = None
            if t.status == "in_progress" and not t.started_at:
                t.started_at = utcnow()
        changed.append("status")
    db.commit()
    db.refresh(t)
    if t.assignee_id != actor.id:  # notify about updates / changes
        if "assignee" in changed:
            notify(db, t.assignee_id, "task", f"Task assigned to you: {t.title}", f"{actor.full_name} assigned you this task.", "/tasks")
        elif set(changed) & {"due_at", "priority", "title", "estimate_minutes", "status"}:
            notify(db, t.assignee_id, "task", f"Task updated: {t.title}", f"{actor.full_name} changed: {', '.join(sorted(set(changed)))}.", "/tasks")
    if old_assignee != t.assignee_id and old_assignee != actor.id:
        notify(db, old_assignee, "task", f"Task reassigned: {t.title}", f"{actor.full_name} reassigned this task.", "/tasks")
    return t
