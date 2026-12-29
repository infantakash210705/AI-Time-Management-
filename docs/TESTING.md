# Testing

| Layer | Command | What it proves |
|---|---|---|
| Backend unit + integration + end-to-end story | `cd backend && pip install -r requirements-dev.txt && python -m pytest -q` | 32 tests: auth/RBAC/rate limit, tasks and assignment rules, projects, privacy, NLP, categoriser, scheduler (no conflicts, within hours, before deadlines, daily cap, impossible deadlines), meeting slots, ML personas, anomaly detection and alerts, estimate learning, assistant, timer/manual/auto tracking, reminders (idempotent), ICS round-trip and feed, SMTP socket delivery, Google deletion sync, reports/CSV/PDF permissions, dashboards, balance, retrain loop, tracker-agent logic, a complete user journey |
| Same suite on PostgreSQL | `TEST_DATABASE_URL=postgresql+psycopg2://user:pw@localhost:5432/db python -m pytest -q` | The Docker database engine behaves like the SQLite default |
| Clock robustness | `FAKE_NOW="2026-11-15 22:00:00" python -m pytest -q` (needs `pip install freezegun`) | Passes on weekends, evenings and other weekdays (scheduler/time logic does not depend on when you run it) |
| Model validation | `cd backend && python scripts/validate_models.py` | Rewrites `docs/ML_VALIDATION.md` (accuracy, R2 vs baseline, persona detection, scheduler vs naive baseline) |
| Frontend unit | `cd frontend && npm test` | helper functions (5 tests) |
| Frontend against the live API | start the API with demo data (`SEED_DEMO=1 uvicorn app.main:app --port 8000`), then `cd frontend && npm test` | 32 tests render every page as employee, manager and admin and fail on any rendering error or error banner; they skip themselves when the API is not running |

## Latest results
See [VALIDATION_REPORT.md](VALIDATION_REPORT.md) for results, limits and pending manual tests.
