import json
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, team_ids
from ..models import Project, User
from ..routers.projects import visible_projects
from ..services import balance

router = APIRouter(tags=["balance"])
DATA = os.path.join(os.path.dirname(__file__), "..", "data", "requirements.json")


@router.get("/balance/overview")
def overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Project progress + workload balance for the projects (and team) the caller can see."""
    projs = [p for p in visible_projects(db, user) if p.status == "active"]
    if user.role == "employee":
        team = [user]
    else:
        ids = {*team_ids(db, user), user.id}
        team = list(db.scalars(select(User).where(User.id.in_(ids), User.is_active.is_(True))))
    return balance.overview(db, projs, team)


@router.get("/balance/projects/{pid}")
def project(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = next((x for x in visible_projects(db, user) if x.id == pid), None)
    if not p:
        raise HTTPException(404, "Project not found")
    return balance.project_balance(db, p, with_series=True)


@router.get("/meta/requirements")
def requirements():
    """Requirement-by-requirement delivery status (also rendered on the 'Delivery' page)."""
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


@router.get("/meta/demo")
def demo_accounts():
    if not settings.seed_demo:
        return {"enabled": False, "accounts": []}
    return {"enabled": True, "password": "Demo@1234", "accounts": [
        {"email": "admin@timeai.dev", "role": "admin", "note": "Admin panel, audit log, model retraining"},
        {"email": "maya@timeai.dev", "role": "manager", "note": "Team dashboard, alerts about her team"},
        {"email": "arjun@timeai.dev", "role": "employee", "note": "Healthy pattern, peak focus late morning"},
        {"email": "priya@timeai.dev", "role": "employee", "note": "Burnout pattern + overloaded deadlines"},
        {"email": "karthik@timeai.dev", "role": "employee", "note": "Procrastination pattern"},
        {"email": "divya@timeai.dev", "role": "employee", "note": "New joiner, little data"}]}
