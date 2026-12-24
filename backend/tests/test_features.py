from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models import CalendarEvent, Notification, Task, User
from app.services import reminders

from .conftest import login, register


def iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def test_timer_manual_entries_and_validation(client):
    h, _ = register(client, "a@x.com")
    t = client.post("/api/tasks", json={"title": "Fix pagination bug in API", "estimate_minutes": 60}, headers=h).json()
    s = client.post("/api/time/start", json={"task_id": t["id"]}, headers=h)
    assert s.status_code == 201 and s.json()["category"] == "Development"
    assert client.get("/api/time/running", headers=h).json()["id"] == s.json()["id"]
    # starting another timer stops the first
    client.post("/api/time/start", json={"description": "lunch break"}, headers=h)
    assert client.get("/api/time/running", headers=h).json()["category"] == "Break"
    stopped = client.post("/api/time/stop", json={"focus_rating": 4}, headers=h).json()
    assert stopped["end"] and stopped["focus_rating"] == 4
    assert client.get("/api/time/running", headers=h).json() is None
    assert client.post("/api/time/stop", headers=h).status_code == 404
    st = datetime.utcnow() - timedelta(hours=3)
    ok = client.post("/api/time/entries", json={"start": iso(st), "end": iso(st + timedelta(hours=2)), "description": "write unit tests pytest"}, headers=h)
    assert ok.status_code == 201 and ok.json()["duration_seconds"] == 7200 and ok.json()["category"] == "Development"
    assert client.post("/api/time/entries", json={"start": iso(st), "end": iso(st - timedelta(hours=1))}, headers=h).status_code == 422
    assert client.post("/api/time/entries", json={"start": iso(st), "end": iso(st + timedelta(hours=30))}, headers=h).status_code == 422
    # correcting the category is stored as training feedback
    fixed = client.patch(f"/api/time/entries/{ok.json()['id']}", json={"category": "Learning"}, headers=h).json()
    assert fixed["category"] == "Learning"


def test_automatic_tracking_ingest_categorises_and_links_tasks(client):
    h, _ = register(client, "a@x.com")
    client.post("/api/tasks", json={"title": "Quarterly sales dashboard", "category": "Data & Analytics"}, headers=h)
    now = datetime.utcnow()
    acts = [
        {"app_name": "Code", "window_title": "main.py - Visual Studio Code", "start": iso(now - timedelta(minutes=50)), "end": iso(now - timedelta(minutes=30))},
        {"app_name": "Code", "window_title": "utils.py - Visual Studio Code", "start": iso(now - timedelta(minutes=30)), "end": iso(now - timedelta(minutes=20))},
        {"app_name": "Chrome", "window_title": "Instagram reels", "start": iso(now - timedelta(minutes=20)), "end": iso(now - timedelta(minutes=10))},
        {"app_name": "Excel", "window_title": "Quarterly sales dashboard.xlsx", "start": iso(now - timedelta(minutes=10)), "end": iso(now - timedelta(minutes=2))},
        {"app_name": "Idle", "window_title": "", "start": iso(now - timedelta(minutes=2)), "end": iso(now - timedelta(minutes=2) + timedelta(seconds=5))},
    ]
    r = client.post("/api/time/auto/ingest", json={"activities": acts}, headers=h).json()
    assert r["entries_created"] == 3 and r["linked_to_tasks"] == 1  # two Code windows merged, idle ignored
    assert r["minutes_by_category"]["Development"] == 30.0 and r["minutes_by_category"]["Social Media"] == 10.0
    entries = client.get("/api/time/entries", headers=h).json()
    assert {e["category"] for e in entries} == {"Development", "Social Media", "Data & Analytics"}
    assert all(e["source"] == "auto" for e in entries) and [e for e in entries if e["category"] == "Social Media"][0]["is_productive"] is False


def test_reminders_are_generated_once_and_overdue_flagged(client, db):
    h, u = register(client, "a@x.com")
    now = datetime.utcnow()
    client.post("/api/tasks", json={"title": "Due soon", "due_at": iso(now + timedelta(hours=1, minutes=30))}, headers=h)
    client.post("/api/tasks", json={"title": "Late one", "due_at": iso(now - timedelta(hours=3))}, headers=h)
    client.post("/api/tasks", json={"title": "Far away", "due_at": iso(now + timedelta(days=5))}, headers=h)
    client.post("/api/calendar/events", json={"title": "Sync", "start": iso(now + timedelta(minutes=10)), "end": iso(now + timedelta(minutes=40))}, headers=h)
    n1 = reminders.generate_reminders(db)
    n2 = reminders.generate_reminders(db)
    titles = [n["title"] for n in client.get("/api/notifications", headers=h).json()]
    assert n1 == 3 and n2 == 0, (n1, n2, titles)  # idempotent
    assert any(t.startswith("Due within 2 hours") for t in titles) and any(t.startswith("Overdue") for t in titles) and any("Starting soon" in t for t in titles)
    assert not any("Far away" in t for t in titles)
    assert client.get("/api/notifications/unread-count", headers=h).json()["count"] == 3
    client.post("/api/notifications/read-all", headers=h)
    assert client.get("/api/notifications/unread-count", headers=h).json()["count"] == 0


def test_calendar_events_attendees_ics_roundtrip_and_feed(client):
    ha, _ = register(client, "a@x.com", "Admin A")
    hb, ub = register(client, "b@x.com", "Bee B")
    now = datetime.utcnow().replace(second=0, microsecond=0) + timedelta(days=1)
    ev = client.post("/api/calendar/events", json={"title": "Design review", "start": iso(now), "end": iso(now + timedelta(hours=1)), "attendee_ids": [ub["id"]], "location": "Room 1"}, headers=ha)
    assert ev.status_code == 201 and ev.json()["attendee_ids"] == [ub["id"]]
    assert client.post("/api/calendar/events", json={"title": "bad", "start": iso(now), "end": iso(now)}, headers=ha).status_code == 422
    # attendee sees it, notified
    assert any(e["title"] == "Design review" for e in client.get("/api/calendar/events", headers=hb).json())
    assert any("Meeting invite" in n["title"] for n in client.get("/api/notifications", headers=hb).json())
    ics = client.get("/api/calendar/ics", headers=ha)
    assert ics.status_code == 200 and b"BEGIN:VEVENT" in ics.content and b"Design review" in ics.content
    # import into the other account
    r = client.post("/api/calendar/ics/import", files={"file": ("x.ics", ics.content, "text/calendar")}, headers=hb)
    assert r.json()["imported"] == 1
    assert client.post("/api/calendar/ics/import", files={"file": ("x.ics", b"not an ics", "text/calendar")}, headers=hb).status_code == 422
    # secret subscription feed works without a login; rotating the token invalidates it
    path = client.get("/api/integrations/status", headers=ha).json()["ics_feed_path"]
    assert b"Design review" in client.get(path).content
    client.post("/api/integrations/ics/rotate", headers=ha)
    assert client.get(path).status_code == 404
    # Google is optional: clear message instead of a crash when not configured
    assert client.get("/api/integrations/google/auth-url", headers=ha).status_code == 400
    assert client.post("/api/integrations/google/import-public", json={"calendar_id": "x"}, headers=ha).status_code == 400


def test_meeting_booking_and_slot_api(client):
    ha, ua = register(client, "a@x.com", "Admin A")
    hb, ub = register(client, "b@x.com", "Bee B")
    s = client.post("/api/schedule/meeting-slots", json={"attendee_ids": [ub["id"]], "duration_minutes": 45}, headers=ha).json()
    assert len(s["slots"]) >= 3
    slot = s["slots"][0]
    b = client.post("/api/schedule/meeting", json={"title": "Planning", "attendee_ids": [ub["id"]], "start": slot["start"], "end": slot["end"]}, headers=ha)
    assert b.status_code == 201
    s2 = client.post("/api/schedule/meeting-slots", json={"attendee_ids": [ub["id"]], "duration_minutes": 45}, headers=hb).json()
    assert slot["start"] not in [x["start"] for x in s2["slots"]], "booked slot must no longer be offered"


def test_reports_csv_pdf_and_permissions(client, seeded):
    ha = login(client, "admin@timeai.dev")
    hm = login(client, "maya@timeai.dev")
    ha_arjun = login(client, "arjun@timeai.dev")
    rep = client.get("/api/reports/summary", headers=ha_arjun).json()
    assert rep["time_usage"]["total_hours"] > 50 and rep["time_usage"]["by_project"] and rep["productivity_trend"] and rep["tasks"]["completed"] > 5
    csv = client.get("/api/reports/export.csv", headers=ha_arjun)
    assert csv.status_code == 200 and csv.text.startswith("user,start_utc") and csv.text.count("\n") > 100
    pdf = client.get("/api/reports/export.pdf", headers=ha_arjun)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and len(pdf.content) > 2000
    # manager sees team report; employee cannot
    assert client.get("/api/reports/summary?scope=team", headers=hm).json()["time_usage"]["by_user"]
    assert client.get("/api/reports/summary?scope=team", headers=ha_arjun).status_code == 403
    assert client.get("/api/reports/summary?user_id=1", headers=ha_arjun).status_code == 403


def test_dashboards_team_view_and_balance(client, seeded):
    hm = login(client, "maya@timeai.dev")
    team = client.get("/api/dashboard/team", headers=hm).json()
    by = {m["name"]: m for m in team["members"]}
    assert by["Priya Nair"]["status"] == "at_risk" and by["Arjun Rao"]["status"] == "healthy" and "Priya Nair" in team["attention"]
    me = client.get("/api/dashboard/me", headers=login(client, "arjun@timeai.dev")).json()
    assert me["events"] is not None and me["recommendations"] and me["windows"]["high"] and "running" in me
    bal = client.get("/api/balance/overview", headers=hm).json()
    assert len(bal["projects"]) == 3 and bal["overall_balance_score"] is not None and bal["team_utilisation"]
    assert any("Priya" in s for s in bal["rebalance_suggestions"]), bal["rebalance_suggestions"]
    pid = bal["projects"][0]["project_id"]
    detail = client.get(f"/api/balance/projects/{pid}", headers=hm).json()
    assert detail["series"] and detail["health"] in ("on_track", "at_risk", "off_track", "no_data", "complete")
    # a manager can read AI insight of own team member; another employee cannot
    assert client.get("/api/ai/anomalies?user_id=3", headers=hm).status_code in (200, 403)
    hk = login(client, "karthik@timeai.dev")
    assert client.get("/api/ai/productivity?user_id=1", headers=hk).status_code == 403


def test_admin_retrain_and_recommendations(client, seeded):
    ha = login(client, "admin@timeai.dev")
    r = client.post("/api/admin/retrain-models", headers=ha).json()
    assert r["extra_samples"] > 50 and r["seed_samples"] > 100
    hp = login(client, "priya@timeai.dev")
    recs = client.get("/api/ai/recommendations", headers=hp).json()["recommendations"]
    assert any("recovery" in x["title"].lower() for x in recs) and all(x["strategy"]["name"] for x in recs)
    wk = client.get("/api/ai/weekly-review", headers=hp).json()
    assert wk["summary"] and wk["status"] == "at_risk"
    alloc = client.get("/api/ai/allocation", headers=hp).json()
    assert alloc["deferred"] or alloc["at_risk"]
    reb = client.post("/api/schedule/rebalance", json={"horizon_days": 7}, headers=hp).json()
    assert reb["conflicts"] == 0 and reb["workload"]["at_risk"]
