from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import audit, require_roles
from ..models import AuditLog, Task, TimeEntry, User
from ..schemas import AdminUserCreate, AdminUserUpdate, UserOut
from ..security import hash_password
from ..services import categorizer, productivity, timeops

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_roles("admin")


@router.get("/users", response_model=list[UserOut])
def users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: AdminUserCreate, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    if body.role not in ("employee", "manager", "admin"):
        raise HTTPException(422, "Invalid role")
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise HTTPException(409, "E-mail already registered")
    u = User(email=body.email.lower(), full_name=body.full_name, hashed_password=hash_password(body.password), role=body.role, manager_id=body.manager_id)
    db.add(u)
    db.commit()
    audit(db, admin.id, "admin_create_user", u.email)
    return u


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: AdminUserUpdate, admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    patch = body.model_dump(exclude_unset=True)
    if u.id == admin.id and (patch.get("role") not in (None, "admin") or patch.get("is_active") is False):
        raise HTTPException(400, "You cannot demote or disable yourself")
    if "manager_id" in patch and patch["manager_id"] is not None:
        mgr = db.get(User, patch["manager_id"])
        if not mgr or mgr.role not in ("manager", "admin") or mgr.id == u.id:
            raise HTTPException(422, "manager_id must reference another manager/admin")
    for k, v in patch.items():
        setattr(u, k, v)
    db.commit()
    audit(db, admin.id, "admin_update_user", f"{u.email}: {patch}")
    return u


@router.get("/audit")
def audit_log(limit: int = 100, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500))).all()
    return [{"id": r.id, "user_id": r.user_id, "action": r.action, "detail": r.detail, "ip": r.ip, "created_at": r.created_at.isoformat() + "Z"} for r in rows]


@router.get("/stats")
def stats(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return {"users": db.scalar(select(func.count(User.id))), "tasks": db.scalar(select(func.count(Task.id))), "time_entries": db.scalar(select(func.count(TimeEntry.id)))}


@router.post("/retrain-models")
def retrain(admin: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Continuous improvement: retrain the categoriser on user-corrected / manual entries and drop cached productivity models."""
    out = categorizer.retrain(timeops.training_pairs(db))
    productivity._cache.clear()
    audit(db, admin.id, "retrain_models", str(out))
    return out
