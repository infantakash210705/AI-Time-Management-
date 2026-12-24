from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.models import CalendarEvent, Task, User
from app.services import allocation, anomaly, categorizer, nlp, productivity, scheduling
from app.services.timeutil import overlaps, to_local, tz_of, work_windows

from .conftest import login

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 11, 12, 6, 0)  # Thursday, naive UTC


# ---------------- NLP ----------------
def test_nlp_extracts_due_priority_duration():
    r = nlp.parse_task("Finish the quarterly report by Friday 5pm, high priority, 2 hours", NOW, IST)
    assert r["title"] == "Finish the quarterly report"
    assert r["due_at"] == datetime(2026, 11, 13, 11, 30)  # 17:00 IST
    assert r["priority"] == 3 and r["estimate_minutes"] == 120


def test_nlp_variants():
    assert nlp.parse_task("add task call the vendor tomorrow at 10:30 urgent", NOW, IST)["due_at"] == datetime(2026, 11, 13, 5, 0)
    assert nlp.parse_task("add task call the vendor tomorrow at 10:30 urgent", NOW, IST)["priority"] == 4
    assert nlp.parse_task("review pull requests in 2 hours", NOW, IST)["due_at"] == datetime(2026, 11, 12, 8, 0)
    assert nlp.parse_task("write docs by 2026-11-30 low priority 1h30m", NOW, IST)["estimate_minutes"] == 90
    assert nlp.parse_task("submit timesheet next monday", NOW, IST)["due_at"].date() == datetime(2026, 11, 16).date()
    r = nlp.parse_task("buy milk", NOW, IST)
    assert r["due_at"] is None and r["priority"] == 2 and r["title"] == "Buy milk"


def test_categorizer_and_productive_flag():
    assert categorizer.classify("Visual Studio Code main.py")[0] == "Development"
    c, conf, prod = categorizer.classify("instagram reels scrolling")
    assert c == "Social Media" and not prod
    assert categorizer.classify("zoom meeting standup")[0] == "Meetings"
    assert categorizer.classify("")[0] == "Other"


# ---------------- scheduling ----------------
def _user(db, **kw):
    from app.security import hash_password
    u = User(email="s@x.com", full_name="Sam Sched", hashed_password=hash_password("Passw0rd!x"), timezone="UTC", **kw)
    db.add(u)
    db.commit()
    return u


def test_auto_schedule_is_conflict_free_and_respects_deadlines_and_hours(db):
    u = _user(db)
    now = datetime(2026, 11, 12, 8, 0)  # Thursday 08:00 UTC
    meeting = CalendarEvent(owner_id=u.id, title="Client call", start=datetime(2026, 11, 12, 10, 0), end=datetime(2026, 11, 12, 11, 0), kind="meeting", fixed=True)
    db.add(meeting)
    for title, due_h, est, prio in (("Build report", 30, 180, 4), ("Review code", 55, 120, 2), ("Plan sprint", 80, 90, 3)):
        db.add(Task(title=title, creator_id=u.id, assignee_id=u.id, priority=prio, estimate_minutes=est, due_at=now + timedelta(hours=due_h), category="Development"))
    db.commit()
    r = scheduling.auto_schedule(db, u, horizon_days=7, now=now)
    assert r["conflicts"] == 0 and r["scheduled_minutes"] >= 390 and not r["unscheduled"]
    blocks = db.scalars(select(CalendarEvent).where(CalendarEvent.kind == "task_block").order_by(CalendarEvent.start)).all()
    wins = work_windows(u, now, now + timedelta(days=8))
    tasks = {t.id: t for t in db.scalars(select(Task))}
    for b in blocks:
        assert b.start >= now
        assert not overlaps((b.start, b.end), (meeting.start, meeting.end))
        assert any(w[0] <= b.start and b.end <= w[1] for w in wins), "block outside working hours / over lunch"
        assert b.end <= tasks[b.task_id].due_at, "block after deadline"
    for a, b in zip(blocks, blocks[1:]):
        assert not overlaps((a.start, a.end), (b.start, b.end))
    # re-running replaces blocks instead of duplicating them
    r2 = scheduling.auto_schedule(db, u, horizon_days=7, now=now)
    assert r2["replaced_blocks"] == len(blocks)
    assert db.scalar(select(__import__("sqlalchemy").func.count(CalendarEvent.id)).where(CalendarEvent.kind == "task_block")) == len(r2["scheduled_blocks"])


def test_scheduler_flags_impossible_deadlines_instead_of_overbooking(db):
    u = _user(db)
    now = datetime(2026, 11, 12, 8, 0)
    db.add(Task(title="Huge job", creator_id=u.id, assignee_id=u.id, priority=4, estimate_minutes=60 * 40, due_at=now + timedelta(hours=10), category="Development"))
    db.commit()
    r = scheduling.auto_schedule(db, u, now=now)
    assert r["at_risk_tasks"] == 1 and r["conflicts"] == 0
    assert all(datetime.fromisoformat(b["end"].rstrip("Z")) <= now + timedelta(hours=10) for b in r["scheduled_blocks"])
    assert allocation.recommend(db, u)["at_risk"], "feasibility check should also flag it"


def test_daily_cap_protects_against_overbooking(db):
    u = _user(db, daily_hours_target=4.0)
    now = datetime(2026, 11, 12, 8, 0)
    for i in range(6):
        db.add(Task(title=f"T{i}", creator_id=u.id, assignee_id=u.id, estimate_minutes=120, due_at=None, category="Admin"))
    db.commit()
    scheduling.auto_schedule(db, u, horizon_days=7, now=now)
    per_day = {}
    for b in db.scalars(select(CalendarEvent).where(CalendarEvent.kind == "task_block")):
        per_day[b.start.date()] = per_day.get(b.start.date(), 0) + (b.end - b.start).total_seconds() / 60
    assert max(per_day.values()) <= 4.0 * 60 * 1.25 + 1


def test_meeting_slots_are_common_free_and_inside_work_hours(db):
    a = _user(db)
    from app.security import hash_password
    from app.models import utcnow
    b = User(email="t@x.com", full_name="Tia T", hashed_password=hash_password("Passw0rd!x"), timezone="UTC", work_start="10:00", work_end="16:00")
    db.add(b)
    db.commit()
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    monday = today + timedelta(days=(7 - today.weekday()) % 7 or 7)  # next Monday: always in the future, Mon+Tue are working days
    busy = (monday.replace(hour=10), monday.replace(hour=12))
    db.add(CalendarEvent(owner_id=b.id, title="Busy", start=busy[0], end=busy[1], kind="meeting"))
    db.commit()
    slots = scheduling.find_meeting_slots(db, [a.id, b.id], 60, monday.replace(hour=8), monday + timedelta(days=2), 8)
    assert slots
    for s in slots:
        st, en = datetime.fromisoformat(s["start"].rstrip("Z")), datetime.fromisoformat(s["end"].rstrip("Z"))
        assert 10 <= st.hour and (en.hour < 16 or (en.hour == 16 and en.minute == 0)), "outside the intersection of both work days"
        assert not overlaps((st, en), busy)
        assert st.weekday() < 5
    assert any(datetime.fromisoformat(s["start"].rstrip("Z")).date() == monday.date() for s in slots)


# ---------------- ML on demo personas ----------------
def test_productivity_model_learns_peak_hours(seeded):
    arjun = seeded.scalar(select(User).where(User.email == "arjun@timeai.dev"))
    rep = productivity.prediction_report(seeded, arjun)
    assert rep["model"] == "gradient_boosting+prior" and rep["samples"] > 100
    assert rep["r2_holdout"] is not None and rep["r2_holdout"] > 0.2
    hours = rep["windows"]["hourly_average"]
    best = max(range(9, 18), key=lambda h: hours[h])
    assert 9 <= best <= 12, f"expected a morning peak, got {best}"
    assert rep["windows"]["high"] and rep["windows"]["low"] and len(rep["heatmap"]) == 7 and len(rep["forecast"]) == 7


def test_anomaly_detection_separates_personas(seeded):
    scan = lambda e: anomaly.scan(seeded, seeded.scalar(select(User).where(User.email == e)))
    healthy, burn, proc, newbie = scan("arjun@timeai.dev"), scan("priya@timeai.dev"), scan("karthik@timeai.dev"), scan("divya@timeai.dev")
    assert healthy["status"] == "healthy" and healthy["burnout_risk"] < 25
    assert burn["status"] == "at_risk" and burn["burnout_risk"] >= 60 and any(a["type"] == "burnout" for a in burn["alerts"])
    assert proc["status"] == "at_risk" and proc["procrastination_risk"] >= 60 and any(a["type"] == "procrastination" for a in proc["alerts"])
    assert newbie["status"] == "healthy"


def test_alerts_reach_user_and_manager(seeded):
    priya = seeded.scalar(select(User).where(User.email == "priya@timeai.dev"))
    maya = seeded.scalar(select(User).where(User.email == "maya@timeai.dev"))
    anomaly.scan(seeded, priya, notify_users=True)
    from app.models import Notification
    mine = seeded.scalars(select(Notification).where(Notification.user_id == priya.id, Notification.kind == "alert")).all()
    mgr = seeded.scalars(select(Notification).where(Notification.user_id == maya.id, Notification.title.like("Priya Nair:%"))).all()
    assert mine and mgr


def test_estimate_correction_learns_from_history(seeded):
    karthik = seeded.scalar(select(User).where(User.email == "karthik@timeai.dev"))
    ratios = allocation.estimate_ratios(seeded, karthik)
    assert ratios["samples"] >= 5 and ratios["overall"] > 1.25  # he under-estimates by ~1.6x


def test_assistant_via_api(client, seeded):
    h = login(client, "arjun@timeai.dev")
    r = client.post("/api/ai/assistant", json={"text": "add task prepare demo slides tomorrow 3pm high priority 90 minutes"}, headers=h).json()
    assert r["intent"] == "add_task" and "Prepare demo slides" in r["reply"]
    assert client.post("/api/ai/assistant", json={"text": "start timer on prepare demo slides"}, headers=h).json()["intent"] == "start_timer"
    assert client.get("/api/time/running", headers=h).json()["description"]
    assert client.post("/api/ai/assistant", json={"text": "stop timer"}, headers=h).json()["intent"] == "stop_timer"
    assert client.post("/api/ai/assistant", json={"text": "plan my week"}, headers=h).json()["data"]["conflicts"] == 0
    m = client.post("/api/ai/assistant", json={"text": "schedule a meeting with Priya tomorrow for 30 minutes"}, headers=h).json()
    assert m["intent"] == "schedule_meeting" and "Booked" in m["reply"]
    assert client.post("/api/ai/assistant", json={"text": "mark prepare demo slides done"}, headers=h).json()["intent"] == "complete_task"
    assert client.post("/api/ai/assistant", json={"text": "how productive am I"}, headers=h).json()["intent"] == "productivity"
    assert client.post("/api/ai/assistant", json={"text": "gibberish blah"}, headers=h).json()["intent"] == "unknown"
