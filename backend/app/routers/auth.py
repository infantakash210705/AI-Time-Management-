from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import audit, get_current_user
from ..models import User
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_token, hash_password, login_limiter, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this e-mail already exists")
    first = (db.scalar(select(func.count(User.id))) or 0) == 0
    tz = body.timezone
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz)
    except Exception:
        tz = "UTC"
    user = User(email=email, full_name=body.full_name.strip(), hashed_password=hash_password(body.password), role="admin" if first else "employee", timezone=tz)
    db.add(user)
    db.commit()
    audit(db, user.id, "register", email, _ip(request))
    return TokenOut(access_token=create_token(user.id), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    if not login_limiter.check(f"{_ip(request)}:{email}"):
        raise HTTPException(429, "Too many login attempts. Try again in a few minutes.")
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(body.password, user.hashed_password):
        audit(db, user.id if user else None, "login_failed", email, _ip(request))
        raise HTTPException(401, "Incorrect e-mail or password")
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    audit(db, user.id, "login", "", _ip(request))
    return TokenOut(access_token=create_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
