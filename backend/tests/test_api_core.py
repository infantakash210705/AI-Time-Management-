from datetime import datetime, timedelta, timezone

from .conftest import register


def iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def test_health_and_security_headers(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "up"
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert b"timeai_http_requests_total" in client.get("/api/metrics").content


def test_auth_flow_and_first_user_is_admin(client):
    h1, u1 = register(client, "a@x.com", "Admin A")
    h2, u2 = register(client, "b@x.com", "Bee B")
    assert u1["role"] == "admin" and u2["role"] == "employee"
    assert client.post("/api/auth/register", json={"email": "a@x.com", "password": "Passw0rd!x", "full_name": "dup"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "c@x.com", "password": "short", "full_name": "c"}).status_code == 422
    assert client.post("/api/auth/login", json={"email": "b@x.com", "password": "wrong-pass"}).status_code == 401
    ok = client.post("/api/auth/login", json={"email": "B@x.com", "password": "Passw0rd!x"})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == "b@x.com"
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_login_rate_limit(client):
    register(client, "a@x.com")
    codes = [client.post("/api/auth/login", json={"email": "a@x.com", "password": "nope-nope"}).status_code for _ in range(12)]
    assert 429 in codes


def test_rbac_admin_endpoints(client):
    ha, _ = register(client, "a@x.com", "Admin")
    he, ue = register(client, "e@x.com", "Emp")
    assert client.get("/api/admin/users", headers=he).status_code == 403
    assert client.get("/api/admin/users", headers=ha).status_code == 200
    assert client.get("/api/dashboard/team", headers=he).status_code == 403
    r = client.patch(f"/api/admin/users/{ue['id']}", json={"role": "manager"}, headers=ha)
    assert r.status_code == 200 and r.json()["role"] == "manager"
    assert client.patch("/api/admin/users/1", json={"role": "employee"}, headers=ha).status_code == 400  # cannot demote self
    assert client.get("/api/admin/audit", headers=ha).json()


def test_task_lifecycle_assignment_rules_and_notifications(client):
    ha, ua = register(client, "a@x.com", "Admin")
    hm, um = register(client, "m@x.com", "Mia Manager")
    he, ue = register(client, "e@x.com", "Eli Emp")
    hf, uf = register(client, "f@x.com", "Fay Other")
    client.patch(f"/api/admin/users/{um['id']}", json={"role": "manager"}, headers=ha)
    client.patch(f"/api/admin/users/{ue['id']}", json={"manager_id": um["id"]}, headers=ha)
    due = iso(datetime.utcnow() + timedelta(days=2))
    # employee cannot assign to someone else
    assert client.post("/api/tasks", json={"title": "x", "assignee_id": uf["id"]}, headers=he).status_code == 403
    # manager can assign to own team member
    r = client.post("/api/tasks", json={"title": "Write API documentation for billing", "assignee_id": ue["id"], "priority": 3, "due_at": due, "estimate_minutes": 90}, headers=hm)
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["assignee_name"] == "Eli Emp" and t["category"] == "Documentation"  # ML auto-tag
    # ...but not to a stranger
    assert client.post("/api/tasks", json={"title": "x", "assignee_id": uf["id"]}, headers=hm).status_code == 403
    # assignee got a notification
    notes = client.get("/api/notifications", headers=he).json()
    assert any("New task assigned" in n["title"] for n in notes)
    # progress rules
    r = client.patch(f"/api/tasks/{t['id']}", json={"progress": 40}, headers=he).json()
    assert r["status"] == "in_progress"
    r = client.patch(f"/api/tasks/{t['id']}", json={"progress": 100}, headers=he).json()
    assert r["status"] == "done" and r["completed_at"]
    # unrelated user cannot see or edit it
    assert client.get(f"/api/tasks/{t['id']}", headers=hf).status_code == 404
    assert client.patch(f"/api/tasks/{t['id']}", json={"title": "hax"}, headers=hf).status_code in (403, 404)
    # filters + search
    assert len(client.get("/api/tasks?q=billing", headers=he).json()) == 1
    assert client.get("/api/tasks?scope=team", headers=hm).json()[0]["id"] == t["id"]
    assert client.delete(f"/api/tasks/{t['id']}", headers=hm).status_code == 204


def test_projects_and_validation(client):
    h, u = register(client, "a@x.com")
    assert client.post("/api/projects", json={"name": "P", "start_date": "2026-05-02", "deadline": "2026-05-01"}, headers=h).status_code == 422
    p = client.post("/api/projects", json={"name": "Alpha", "budget_hours": 100, "color": "#112233"}, headers=h).json()
    assert p["member_ids"] == [u["id"]]
    assert client.post("/api/tasks", json={"title": "t", "project_id": 999}, headers=h).status_code == 404
    assert client.post("/api/tasks", json={"title": "", }, headers=h).status_code == 422
    assert client.post("/api/tasks", json={"title": "t", "priority": 9}, headers=h).status_code == 422


def test_privacy_export_and_delete(client):
    ha, _ = register(client, "a@x.com", "Admin")
    he, ue = register(client, "e@x.com", "Emp")
    client.post("/api/tasks", json={"title": "Private thing"}, headers=he)
    exp = client.get("/api/users/me/export", headers=he).json()
    assert exp["profile"]["email"] == "e@x.com" and "hashed_password" not in exp["profile"] and exp["tasks"][0]["title"] == "Private thing"
    assert client.delete("/api/users/me", headers=he).status_code == 204
    assert client.post("/api/auth/login", json={"email": "e@x.com", "password": "Passw0rd!x"}).status_code == 401
