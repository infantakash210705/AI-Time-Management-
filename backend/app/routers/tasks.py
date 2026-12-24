from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete as sa_delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, team_ids
from ..models import CalendarEvent, Task, User
from ..schemas import TaskIn, TaskOut, TaskUpdate
from ..services import taskops

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(scope: str = Query("mine", pattern="^(mine|created|team|all)$"), status: str | None = None, project_id: int | None = None, assignee_id: int | None = None,
               q: str | None = None, limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Task)
    if scope == "mine":
        stmt = stmt.where(Task.assignee_id == user.id)
    elif scope == "created":
        stmt = stmt.where(Task.creator_id == user.id)
    elif scope == "team":
        if user.role == "employee":
            raise HTTPException(403, "Managers and admins only")
        stmt = stmt.where(Task.assignee_id.in_(team_ids(db, user) or [-1]))
    else:
        f = taskops.visible_filter(db, user)
        if f is not None:
            stmt = stmt.where(f)
    if status:
        stmt = stmt.where(Task.status == status)
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if assignee_id:
        stmt = stmt.where(Task.assignee_id == assignee_id)
    if q:
        stmt = stmt.where(Task.title.ilike(f"%{q}%"))
    stmt = stmt.order_by(Task.status == "done", Task.due_at.is_(None), Task.due_at, Task.priority.desc()).limit(limit).offset(offset)
    return taskops.serialize_many(db, list(db.scalars(stmt).unique()))


@router.post("", response_model=TaskOut, status_code=201)
def create(body: TaskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return taskops.serialize(taskops.create_task(db, user, body))


def _get(db: Session, user: User, tid: int) -> Task:
    t = db.get(Task, tid)
    if not t or not taskops.can_view(db, user, t):
        raise HTTPException(404, "Task not found")
    return t


@router.get("/{tid}", response_model=TaskOut)
def get_task(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return taskops.serialize_many(db, [_get(db, user, tid)])[0]


@router.patch("/{tid}", response_model=TaskOut)
def update(tid: int, body: TaskUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return taskops.serialize_many(db, [taskops.update_task(db, user, _get(db, user, tid), body)])[0]


@router.delete("/{tid}", status_code=204)
def delete(tid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _get(db, user, tid)
    if not taskops.can_edit(db, user, t):
        raise HTTPException(403, "Not allowed to delete this task")
    db.execute(sa_delete(CalendarEvent).where(CalendarEvent.task_id == tid))
    db.delete(t)
    db.commit()
