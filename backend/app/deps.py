"""Authentication + role-based access control (RBAC) dependencies."""
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if creds is None:
        raise HTTPException(401, "Not authenticated")
    try:
        payload = decode_token(creds.credentials)
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid or expired token")
    if user is None or not user.is_active:
        raise HTTPException(401, "Account disabled or not found")
    return user


def require_roles(*roles: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, f"Requires role: {', '.join(roles)}")
        return user
    return dep


def team_ids(db: Session, user: User) -> list[int]:
    """User ids the actor may supervise: managers -> direct reports, admins -> everyone."""
    if user.role == "admin":
        return list(db.scalars(select(User.id)))
    if user.role == "manager":
        return list(db.scalars(select(User.id).where(User.manager_id == user.id)))
    return []


def can_access_user(db: Session, actor: User, target_id: int) -> bool:
    return actor.id == target_id or actor.role == "admin" or (actor.role == "manager" and target_id in team_ids(db, actor))


def audit(db: Session, user_id: int | None, action: str, detail: str = "", ip: str = "") -> None:
    from .models import AuditLog
    db.add(AuditLog(user_id=user_id, action=action, detail=detail[:400], ip=ip))
    db.commit()
