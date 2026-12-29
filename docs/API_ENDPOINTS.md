# API endpoints

74 endpoints, generated from the running application's OpenAPI schema (interactive docs: `/docs` on the backend, e.g. http://localhost:8000/docs). All endpoints except register, login, health, demo-accounts, requirements and the secret calendar feed need `Authorization: Bearer <token>`. (`GET /api/metrics` and `GET /api/integrations/google/callback` are excluded from the OpenAPI schema.)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/admin/audit` | Audit Log |
| POST | `/api/admin/retrain-models` | Continuous improvement: retrain the categoriser on user-corrected / manual entries and drop cached productivity models. |
| GET | `/api/admin/stats` | Stats |
| GET | `/api/admin/users` | Users |
| POST | `/api/admin/users` | Create User |
| PATCH | `/api/admin/users/{user_id}` | Update User |
| GET | `/api/ai/allocation` | Alloc |
| GET | `/api/ai/anomalies` | Anomalies |
| POST | `/api/ai/anomalies/scan` | Run the detectors now and notify the user (and the manager for warnings). |
| POST | `/api/ai/assistant` | Text / voice command interface ('add task ...', 'plan my week', 'start timer on ...'). |
| POST | `/api/ai/nlp/parse` | Preview how free text is understood (no task is created). |
| GET | `/api/ai/productivity` | Predicted productivity heat-map (7x24), best/worst windows and a 7-day forecast. |
| GET | `/api/ai/recommendations` | Recs |
| GET | `/api/ai/weekly-review` | Weekly |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Me |
| POST | `/api/auth/register` | Register |
| GET | `/api/balance/overview` | Project progress + workload balance for the projects (and team) the caller can see. |
| GET | `/api/balance/projects/{pid}` | Project |
| GET | `/api/calendar/events` | List Events |
| POST | `/api/calendar/events` | Create Event |
| DELETE | `/api/calendar/events/{eid}` | Delete Event |
| PATCH | `/api/calendar/events/{eid}` | Update Event |
| GET | `/api/calendar/feed/{token}.ics` | Secret subscription URL - add it to Google Calendar / Outlook / Apple Calendar ('From URL'). |
| GET | `/api/calendar/ics` | Export Ics |
| POST | `/api/calendar/ics/import` | Import Ics |
| GET | `/api/dashboard/me` | Dashboard |
| GET | `/api/dashboard/team` | Team Dashboard |
| GET | `/api/health` | Health |
| DELETE | `/api/integrations/google` | Disconnect |
| GET | `/api/integrations/google/auth-url` | Auth Url |
| POST | `/api/integrations/google/import-public` | Import Public |
| POST | `/api/integrations/google/sync` | Sync |
| POST | `/api/integrations/ics/rotate` | Rotate |
| GET | `/api/integrations/status` | Status |
| GET | `/api/meta/demo` | Demo Accounts |
| GET | `/api/meta/requirements` | Requirement-by-requirement delivery status (also rendered on the 'Delivery' page). |
| GET | `/api/notifications` | List Notifications |
| POST | `/api/notifications/read-all` | Read All |
| POST | `/api/notifications/test-email` | Send a test e-mail to the signed-in user to verify SMTP configuration |
| GET | `/api/notifications/unread-count` | Unread |
| POST | `/api/notifications/{nid}/read` | Mark Read |
| GET | `/api/projects` | List Projects |
| POST | `/api/projects` | Create Project |
| DELETE | `/api/projects/{pid}` | Delete Project |
| PATCH | `/api/projects/{pid}` | Update Project |
| GET | `/api/reports/export.csv` | Export Csv |
| GET | `/api/reports/export.pdf` | Export Pdf |
| GET | `/api/reports/summary` | Summary |
| POST | `/api/schedule/auto` | Automatically schedule open tasks into focus blocks (conflict-free, deadline-aware, productivity-aware). |
| POST | `/api/schedule/meeting` | Book Meeting |
| POST | `/api/schedule/meeting-slots` | Meeting Slots |
| POST | `/api/schedule/rebalance` | Dynamic re-planning when workload / priorities / meetings changed. |
| GET | `/api/tasks` | List Tasks |
| POST | `/api/tasks` | Create |
| DELETE | `/api/tasks/{tid}` | Delete |
| GET | `/api/tasks/{tid}` | Get Task |
| PATCH | `/api/tasks/{tid}` | Update |
| POST | `/api/time/auto/classify` | Classify |
| POST | `/api/time/auto/ingest` | Automatic time tracking endpoint used by tracker-agent/agent.py (and the demo simulator in the UI). |
| GET | `/api/time/categories` | Categories |
| GET | `/api/time/entries` | Entries |
| POST | `/api/time/entries` | Add Entry |
| DELETE | `/api/time/entries/{eid}` | Delete Entry |
| PATCH | `/api/time/entries/{eid}` | Update Entry |
| GET | `/api/time/running` | Get Running |
| POST | `/api/time/start` | Start |
| POST | `/api/time/stop` | Stop |
| GET | `/api/users/directory` | Minimal directory (name only) so people can pick attendees / assignees. |
| DELETE | `/api/users/me` | Right to erasure (GDPR art. 17): deletes the account and personal data. |
| GET | `/api/users/me` | Get Me |
| PATCH | `/api/users/me` | Update Me |
| GET | `/api/users/me/export` | Data portability (GDPR art. 20): everything stored about the user as JSON. |
| GET | `/api/users/team` | Team |
