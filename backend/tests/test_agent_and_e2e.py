import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone

from .conftest import register

_spec = importlib.util.spec_from_file_location("agent", os.path.join(os.path.dirname(__file__), "..", "..", "tracker-agent", "agent.py"))
agent = importlib.util.module_from_spec(_spec)
sys.modules["agent"] = agent  # dataclasses need the module registered
_spec.loader.exec_module(agent)


def test_agent_merges_samples_drops_noise_and_redacts():
    t = agent.Tracker(gap=15)
    for i in range(0, 60, 5):
        t.add(1000 + i, "Code", "main.py")          # 55 s of VS Code
    for i in range(60, 70, 5):
        t.add(1000 + i, "Chrome", "Reddit")          # 5 s blip -> dropped
    for i in range(70, 130, 5):
        t.add(1000 + i, "Code", "main.py")           # back to code (new segment)
    segs = t.pop_done(include_current=True)
    assert [(s.app, round(s.end - s.start)) for s in segs] == [("Code", 55), ("Code", 55)]
    import re
    payload = agent.to_payload(segs, no_titles=True, ignore=None)
    assert payload[0]["window_title"] == "" and payload[0]["start"].endswith("Z")
    assert agent.to_payload(segs, no_titles=False, ignore=re.compile("main", re.I)) == []


def test_end_to_end_story(client):
    """A new user's whole journey through the REST API."""
    h, user = register(client, "story@x.com", "Sky Story", tz="Asia/Kolkata")
    assert user["timezone"] == "Asia/Kolkata"
    client.patch("/api/users/me", json={"work_start": "08:00", "work_end": "17:00", "daily_hours_target": 5}, headers=h)
    proj = client.post("/api/projects", json={"name": "Launch", "deadline": "2027-01-31", "budget_hours": 50}, headers=h).json()
    # natural language -> task, then a second one by form
    r = client.post("/api/ai/assistant", json={"text": "add task write the launch announcement in Launch project by next friday 4pm high priority 2 hours"}, headers=h).json()
    assert r["intent"] == "add_task"
    client.post("/api/tasks", json={"title": "Review pricing page", "project_id": proj["id"], "estimate_minutes": 45, "priority": 2}, headers=h)
    tasks = client.get("/api/tasks", headers=h).json()
    assert len(tasks) == 2 and tasks[0]["priority"] == 3 and tasks[0]["project_name"] == "Launch" and tasks[0]["estimate_minutes"] == 120
    # AI planning
    plan = client.post("/api/schedule/auto", json={"horizon_days": 5}, headers=h).json()
    assert plan["conflicts"] == 0 and plan["scheduled_minutes"] >= 165 and not plan["unscheduled"]
    events = client.get("/api/calendar/events", headers=h).json()
    assert sum(e["kind"] == "task_block" for e in events) == len(plan["scheduled_blocks"])
    # track time, finish a task
    client.post("/api/time/start", json={"task_id": tasks[1]["id"]}, headers=h)
    done = client.post("/api/time/stop", json={"focus_rating": 5}, headers=h).json()
    assert done["category"] and done["project_id"] == proj["id"]
    client.patch(f"/api/tasks/{tasks[1]['id']}", json={"status": "done"}, headers=h)
    # insights work from day one (prior-only model, no crash with no history)
    pr = client.get("/api/ai/productivity", headers=h).json()
    assert pr["model"] == "circadian_prior" and pr["windows"]["high"]
    assert client.get("/api/ai/anomalies", headers=h).json()["status"] == "healthy"
    assert client.get("/api/ai/recommendations", headers=h).json()["recommendations"]
    # reports + dashboard + balance
    assert client.get("/api/reports/summary", headers=h).json()["tasks"]["completed"] == 1
    dash = client.get("/api/dashboard/me", headers=h).json()
    assert dash["status"] == "healthy" and dash["next_tasks"]
    assert client.get("/api/balance/overview", headers=h).json()["projects"][0]["tasks_total"] == 2
    assert client.get("/api/reports/export.pdf", headers=h).content.startswith(b"%PDF")
