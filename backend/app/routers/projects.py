from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import audit, get_current_user, require_roles
from ..models import Project, ProjectMember, Task, User
from ..schemas import ProjectIn, ProjectOut, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


def _out(db: Session, p: Project) -> ProjectOut:
    o = ProjectOut.model_validate(p)
    o.member_ids = list(db.scalars(select(ProjectMember.user_id).where(ProjectMember.project_id == p.id)))
    o.task_count = db.scalar(select(func.count(Task.id)).where(Task.project_id == p.id)) or 0
    o.done_count = db.scalar(select(func.count(Task.id)).where(Task.project_id == p.id, Task.status == "done")) or 0
    return o


def visible_projects(db: Session, user: User) -> list[Project]:
    q = select(Project).order_by(Project.name)
    if user.role != "admin":
        mine = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
        q = q.where(or_(Project.owner_id == user.id, Project.id.in_(mine)))
    return list(db.scalars(q))


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(db, p) for p in visible_projects(db, user)]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.start_date and body.deadline and body.deadline < body.start_date:
        raise HTTPException(422, "Deadline is before the start date")
    p = Project(**body.model_dump(exclude={"member_ids"}), owner_id=user.id)
    db.add(p)
    db.flush()
    for uid in {user.id, *body.member_ids}:
        if db.get(User, uid):
            db.add(ProjectMember(project_id=p.id, user_id=uid))
    db.commit()
    return _out(db, p)


def _get_owned(db: Session, user: User, pid: int) -> Project:
    p = db.get(Project, pid)
    if not p:
        raise HTTPException(404, "Project not found")
    if user.role != "admin" and p.owner_id != user.id:
        raise HTTPException(403, "Only the project owner or an admin can change this project")
    return p


@router.patch("/{pid}", response_model=ProjectOut)
def update_project(pid: int, body: ProjectUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_owned(db, user, pid)
    patch = body.model_dump(exclude_unset=True)
    members = patch.pop("member_ids", None)
    for k, v in patch.items():
        setattr(p, k, v)
    if members is not None:
        db.query(ProjectMember).filter(ProjectMember.project_id == pid).delete()
        for uid in {p.owner_id, *members}:
            db.add(ProjectMember(project_id=pid, user_id=uid))
    db.commit()
    return _out(db, p)


@router.delete("/{pid}", status_code=204)
def delete_project(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _get_owned(db, user, pid)
    audit(db, user.id, "delete_project", p.name)
    db.delete(p)
    db.commit()
