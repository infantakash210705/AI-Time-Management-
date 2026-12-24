from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import can_access_user, get_current_user, team_ids
from ..models import CalendarEvent, Task, User, utcnow
from ..schemas import _to_naive_utc
from ..services import allocation, anomaly, metrics, productivity, recommendations, reports, timeops
from ..services.timeutil import local_to_utc, to_local, tz_of

router = APIRouter(tags=["reports"])


def _scope(db: Session, actor: User, user_id: int | None, scope: str) -> tuple[list[int], str]:
    if scope == "team":
        if actor.role == "employee":
            raise HTTPException(403, "Managers and admins only")
        ids = team_ids(db, actor)
        return (ids or [actor.id]), "Team"
    uid = user_id or actor.id
    if not can_access_user(db, actor, uid):
        raise HTTPException(403, "Not allowed to view this user's report")
    return [uid], db.get(User, uid).full_name


def _range(start: datetime | None, end: datetime | None):
    end = _to_naive_utc(end) if end else utcnow() + timedelta(days=1)
    start = _to_naive_utc(start) if start else end - timedelta(days=30)
    return start, end


@router.get("/reports/summary")
def summary(start: datetime | None = None, end: datetime | None = None, user_id: int | None = None, scope: str = Query("user", pattern="^(user|team)$"),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids, _ = _scope(db, user, user_id, scope)
    s, e = _range(start, end)
    return reports.full_report(db, ids, s, e)


@router.get("/reports/export.csv")
def export_csv(start: datetime | None = None, end: datetime | None = None, user_id: int | None = None, scope: str = Query("user", pattern="^(user|team)$"),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids, _ = _scope(db, user, user_id, scope)
    s, e = _range(start, end)
    return Response(reports.to_csv(db, ids, s, e), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=timeai-report.csv"})


@router.get("/reports/export.pdf")
def export_pdf(start: datetime | None = None, end: datetime | None = None, user_id: int | None = None, scope: str = Query("user", pattern="^(user|team)$"),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids, who = _scope(db, user, user_id, scope)
    s, e = _range(start, end)
    pdf = reports.to_pdf(reports.full_report(db, ids, s, e), f"Time report - {who}", f"{s:%d %b %Y} to {e:%d %b %Y}")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=timeai-report.pdf"})


def _kpis(db: Session, u: User) -> dict:
    k = metrics.kpis(db, u, 7)
    scan = anomaly.scan(db, u)
    rec = allocation.recommend(db, u)
    return {"user_id": u.id, "name": u.full_name, "job_title": u.job_title, "kpis": k, "burnout_risk": scan["burnout_risk"], "procrastination_risk": scan["procrastination_risk"],
            "status": scan["status"], "alerts": [a for a in scan["alerts"] if a["type"] != "statistical"], "workload_utilisation": rec["utilisation"],
            "open_tasks": len([1 for t in db.scalars(select(Task).where(Task.assignee_id == u.id, Task.status != "done"))]), "at_risk_tasks": len(rec["at_risk"])}


@router.get("/dashboard/me")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utcnow()
    tz = tz_of(user)
    day0 = to_local(now, tz).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    lo, hi = local_to_utc(day0, tz), local_to_utc(day0 + timedelta(days=1), tz)
    from ..routers.calendar import _mine, _out
    evs = db.scalars(select(CalendarEvent).where(_mine(user.id), CalendarEvent.start < hi, CalendarEvent.end > lo).order_by(CalendarEvent.start)).all()
    from ..models import TimeEntry
    today_entries = db.scalars(select(TimeEntry).where(TimeEntry.user_id == user.id, TimeEntry.start >= lo, TimeEntry.start < hi)).all()
    tracked = sum((e.duration_seconds if e.end else (now - e.start).total_seconds()) for e in today_entries) / 60
    prod = sum((e.duration_seconds if e.end else (now - e.start).total_seconds()) for e in today_entries if e.is_productive and e.category != "Break") / 60
    open_tasks = db.scalars(select(Task).where(Task.assignee_id == user.id, Task.status != "done").order_by(Task.due_at.is_(None), Task.due_at).limit(8)).all()
    from ..services import taskops
    scan = anomaly.scan(db, user)
    run = timeops.running(db, user.id)
    pr = productivity.windows(db, user)
    return {"now": now.isoformat(timespec="seconds") + "Z", "day_start": lo.isoformat(timespec="seconds") + "Z", "day_end": hi.isoformat(timespec="seconds") + "Z",
            "events": [_out(db, e).model_dump(mode="json") for e in evs], "hourly_prediction": pr["hourly_average"], "windows": pr,
            "today": {"tracked_minutes": round(tracked), "productive_minutes": round(prod)}, "week": metrics.kpis(db, user, 7),
            "next_tasks": [t.model_dump(mode="json") for t in taskops.serialize_many(db, list(open_tasks))], "burnout_risk": scan["burnout_risk"], "procrastination_risk": scan["procrastination_risk"],
            "status": scan["status"], "alerts": [a for a in scan["alerts"] if a["type"] != "statistical"][:4], "recommendations": recommendations.build(db, user)[:3],
            "running": None if not run else {"id": run.id, "description": run.description, "category": run.category, "start": run.start.isoformat(timespec="seconds") + "Z"}}


@router.get("/dashboard/team")
def team_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == "employee":
        raise HTTPException(403, "Managers and admins only")
    ids = [i for i in team_ids(db, user) if i != user.id]
    members = [_kpis(db, u) for u in db.scalars(select(User).where(User.id.in_(ids), User.is_active.is_(True)).order_by(User.full_name))]
    return {"members": members, "attention": [m["name"] for m in members if m["status"] == "at_risk"],
            "avg_productive_ratio": round(sum(m["kpis"]["productive_ratio"] for m in members) / len(members), 3) if members else 0}
