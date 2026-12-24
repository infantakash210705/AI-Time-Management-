# Testing

| Layer | Command | What it proves |
|---|---|---|
| Backend unit + integration + end-to-end story | `cd backend && pip install -r requirements-dev.txt && python -m pytest -q` | 29 tests: auth/RBAC/rate limit, tasks and assignment rules, projects, privacy, NLP, categoriser, scheduler (no conflicts, within hours, before deadlines, daily cap, impossible deadlines), meeting slots, ML personas, anomaly detection and alerts, estimate learning, assistant, timer/manual/auto tracking, reminders (idempotent), ICS round-trip and feed, reports/CSV/PDF permissions, dashboards, balance, retrain loop, tracker-agent logic, a complete user journey |
| Same suite on PostgreSQL | `TEST_DATABASE_URL=postgresql+psycopg2://user:pw@localhost:5432/db python -m pytest -q` | The Docker database engine behaves like the SQLite default |
| Clock robustness | `FAKE_NOW="2026-11-15 22:00:00" python -m pytest -q` (needs `pip install freezegun`) | Passes on weekends, evenings and other weekdays (scheduler/time logic does not depend on when you run it) |
| Model validation | `cd backend && python scripts/validate_models.py` | Rewrites `docs/ML_VALIDATION.md` (accuracy, R2 vs baseline, persona detection, scheduler vs naive baseline) |
| Frontend unit | `cd frontend && npm test` | helper functions (5 tests) |
| Frontend against the live API | start the API with demo data (`SEED_DEMO=1 uvicorn app.main:app --port 8000`), then `cd frontend && npm test` | 32 tests render every page as employee, manager and admin and fail on any rendering error or error banner; they skip themselves when the API is not running |

## Results recorded while building
* Backend: 29/29 on SQLite, 29/29 on PostgreSQL 16, 29/29 under five different frozen clocks.
* Frontend: 5 unit + 32 live-API render tests = 37/37; `vite build` succeeds.
* Production-style start: `gunicorn -w 2 -k uvicorn.workers.UvicornWorker` on PostgreSQL seeded the demo exactly once (6 users) with no errors; login, anomaly scan and auto-schedule worked.

## Not covered (be aware)
* No visual/browser-driven test (no browser in the build environment) - the render tests check that every page mounts with real data and no error banners, not pixel layout.
* Microphone capture (voice) is browser-side; the text path behind it is tested.
* Google Calendar sync and SMTP delivery need your credentials; their not-configured/error paths are tested, live calls are not.
* No load/performance test; Docker compose was not executed.
