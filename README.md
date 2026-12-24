# TimeAI - Time Management System using AI

A complete, **100% free / open-source** time-management platform built to the assignment brief (`AI_Time_mgmt.docx`): task and project management, AI scheduling, productivity prediction, burnout and procrastination detection, natural-language and voice commands, automatic time tracking, calendar integration, reminders, reports and manager dashboards.

* Stack: **React + Vite** (frontend) - **FastAPI** (Python backend) - **PostgreSQL** - **scikit-learn** and **spaCy** (AI/NLP) - Docker Compose. No paid service is required anywhere.
* Requirement coverage: [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) (also shown inside the app on the **Requirements** page): **52 of 57 items fully done, 5 ready but need something only you can supply** (Google credentials, SMTP server, domain, cloud account, a Docker run) - each one is spelled out, nothing is hidden.
* Progress / balance across the three phases: [docs/PROGRESS_REPORT.md](docs/PROGRESS_REPORT.md) and the in-app **Project balance** page.

## Quick start (Docker)
```bash
cp .env.example .env            # edit SECRET_KEY / POSTGRES_PASSWORD; optionally DEMO_TIMEZONE=Asia/Kolkata etc.
docker compose up --build       # http://localhost:8080
```
Sign in with a demo account (password **Demo@1234**): `admin@timeai.dev`, `maya@timeai.dev` (manager), `arjun@timeai.dev` (healthy), `priya@timeai.dev` (burnout pattern), `karthik@timeai.dev` (procrastination pattern), `divya@timeai.dev` (new joiner). The login page lists them. Each has 8 weeks of realistic history so every AI feature has data on first launch. Set `SEED_DEMO=0` for a clean install - the first account you register becomes the administrator.

Without Docker see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) section 2 (Python venv + `npm run dev`; SQLite is used automatically if you do not set `DATABASE_URL`).

## Your Google Calendar API key
Google is optional - the default integration (a private subscription URL + .ics import/export) works with Google, Outlook and Apple Calendar and costs nothing. To use Google directly put your key in `.env`:
* `GOOGLE_API_KEY` - lets the app **read public** Google calendars (Settings > Calendar integrations > Import).
* `GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` (free OAuth client) - **two-way sync**: AI-planned blocks and meetings are pushed to your calendar and your events are pulled in. Google does not allow writing with a bare API key, hence OAuth. Steps are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) section 6.
The Google code could not be run against Google's servers in the build environment (it needs your credentials); its not-configured and error paths are tested.

## What is inside
| Area | Highlights |
|---|---|
| Tasks and projects | board, natural-language quick add, assignment rules by role, progress, overdue flags, projects with budget and deadline |
| AI scheduling | auto-plan day/week into focus blocks in your best hours, around meetings/lunch/deadlines, conflict-free, flags impossible deadlines, dynamic rebalance, smart meeting finder across attendees |
| Time allocation | learns how long tasks really take, corrects estimates, shares capacity by urgency, deadline-feasibility check |
| Productivity prediction | gradient-boosting model + circadian prior, 7x24 heat-map, peak/low windows, 7-day forecast |
| Anomaly detection | burnout and procrastination risk (rules + IsolationForest), alerts to users and managers |
| Recommendations | named strategies (Pomodoro, time blocking, Eisenhower ...) and free tools, weekly review |
| NLP and voice | spaCy + rules + ML understand sentences; browser speech recognition feeds the same assistant ("plan my week", "start timer on ...") |
| Time tracking | timer, manual, Pomodoro, **automatic tracker agent** with ML categorisation and task matching, correction feedback loop |
| Calendar and reminders | ICS feed/import/export, optional Google, reminders at 24 h / 2 h / overdue / 15 min, bell + desktop + e-mail (SMTP) |
| Reports and dashboards | time usage, trends, task completion, CSV/PDF export, personal and manager dashboards, project balance |
| Security and ops | bcrypt, JWT, RBAC, rate limit, headers, audit log, encrypted tokens, data export/erasure, health, Prometheus metrics, CI |

Extras beyond the brief: the live **day ribbon**, wellbeing gauges, **Project balance** (schedule performance + workload evenness), **Requirements** page, weekly AI review, language-understanding lab, demo personas with measurable ground truth, model-validation script.

## Layout
```
backend/        FastAPI app (app/routers, app/services = business logic + AI), tests/, scripts/validate_models.py
frontend/       React SPA (src/pages, src/components), Vitest tests
tracker-agent/  cross-platform automatic time tracker (stdlib only)
docs/           ARCHITECTURE, API_ENDPOINTS, USER_STORIES, WIREFRAMES, DEPLOYMENT, TESTING, ML_VALIDATION,
                REQUIREMENTS_TRACEABILITY, PROGRESS_REPORT
docker-compose.yml  .env.example  .github/workflows/ci.yml
```

## Run the tests
```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest -q          # 29 tests
cd backend && python scripts/validate_models.py                                    # rewrites docs/ML_VALIDATION.md
cd frontend && npm install && npm test                                             # 5 unit tests (+32 UI tests if the API is running with demo data)
```
Details and the results recorded while building: [docs/TESTING.md](docs/TESTING.md).

## Honest limits
* Docker Compose itself was not executed in the build sandbox (no Docker); the same pieces were run directly: PostgreSQL 16 + 2 gunicorn workers + the full test suites.
* No browser was available, so screens were verified by rendering every page against the live API in automated tests, not by eye or screenshot. Expect to polish spacing/wording when you first look at it.
* Voice capture, Google sync, SMTP delivery and the OS window capture of the tracker agent need your machine/credentials and are not covered by automated tests.
* Demo data is synthetic; ML numbers show the pipeline works, not real-world accuracy. The activity categoriser starts modest (about 68% cross-validated on its small seed set) and improves as users correct entries.
* Recurring (RRULE) events are not expanded when importing .ics; no load test was run; schema migrations (Alembic) are not included.
