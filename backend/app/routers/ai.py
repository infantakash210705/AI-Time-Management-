from datetime import timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import can_access_user, get_current_user
from ..models import Project, User, utcnow
from ..schemas import NLPIn
from ..services import allocation, anomaly, assistant, nlp, productivity, recommendations
from ..services.timeutil import tz_of

router = APIRouter(prefix="/ai", tags=["ai"])


def _target(db: Session, actor: User, user_id: int | None) -> User:
    from fastapi import HTTPException
    if user_id is None or user_id == actor.id:
        return actor
    if not can_access_user(db, actor, user_id):
        raise HTTPException(403, "Not allowed to view this user")
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    return u


@router.get("/productivity")
def productivity_prediction(user_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Predicted productivity heat-map (7x24), best/worst windows and a 7-day forecast."""
    return productivity.prediction_report(db, _target(db, user, user_id))


@router.get("/anomalies")
def anomalies(user_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return anomaly.scan(db, _target(db, user, user_id), notify_users=False)


@router.post("/anomalies/scan")
def anomaly_scan_and_alert(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Run the detectors now and notify the user (and the manager for warnings)."""
    return anomaly.scan(db, user, notify_users=True)


@router.get("/recommendations")
def recs(user_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"recommendations": recommendations.build(db, _target(db, user, user_id))}


@router.get("/allocation")
def alloc(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return allocation.recommend(db, user)


@router.get("/weekly-review")
def weekly(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return recommendations.weekly_review(db, user)


@router.post("/nlp/parse")
def parse(body: NLPIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Preview how free text is understood (no task is created)."""
    projects = [{"id": p.id, "name": p.name} for p in db.scalars(select(Project))]
    users = [{"id": u.id, "full_name": u.full_name} for u in db.scalars(select(User).where(User.is_active.is_(True)))]
    r = nlp.parse_task(body.text, utcnow(), tz_of(user), projects, users)
    r["due_at"] = r["due_at"].isoformat(timespec="seconds") + "Z" if r["due_at"] else None
    return r


@router.post("/assistant")
def command(body: NLPIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Text / voice command interface ('add task ...', 'plan my week', 'start timer on ...')."""
    return assistant.handle(db, user, body.text)
