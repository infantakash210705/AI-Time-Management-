# TimeAI — AI-Powered Time Management System

Full-stack task, calendar, and productivity management system with AI scheduling, productivity prediction, burnout/procrastination anomaly detection, NLP/voice commands, automatic time tracking, email reminders, and Google Calendar / ICS synchronization.

- **Live Deployed Application (HTTPS):** https://timeai-xmcj.onrender.com
- **Live Health Check:** https://timeai-xmcj.onrender.com/api/health
- **GitHub Repository:** https://github.com/infantakash210705/AI-Time-Management-

## Key Features

- **User & Team Management:** JWT authentication, bcrypt password hashing, RBAC (`employee`, `manager`, `admin`), login rate limiting, audit log, GDPR-style JSON data export & account deletion.
- **Tasks & Projects:** Create, assign, track progress, deadlines, priorities, overdue alerts, and per-project budgets.
- **AI Scheduling & Meeting Finder:** Conflict-free, deadline-aware, focus-energy-optimized auto-scheduler (`/api/schedule/auto`), dynamic rebalancing (`/api/schedule/rebalance`), smart meeting slot finder, and daily load cap.
- **AI / ML Engine (`scikit-learn` + `spaCy`):**
  - Activity categoriser (keyword layer + TF-IDF + Logistic Regression with user-correction retraining loop)
  - Productivity predictor (Gradient Boosting + circadian prior, 7×24 heat-map & 7-day forecast)
  - Anomaly detection (explainable rules + IsolationForest for burnout/procrastination alerts)
  - Natural language task parser & conversational assistant + browser Web Speech API voice commands
  - Personalized recommendations & historical estimate-accuracy correction
- **Calendar Integration:** Free ICS export/import & secret subscription feed URL (Google, Outlook, Apple, Thunderbird) plus optional two-way Google Calendar OAuth2 sync (auto-sync every 5 min).
- **Time Tracking:** Live Pomodoro/work timer, manual entries, and optional foreground-window auto-tracking agent ([tracker-agent/agent.py](tracker-agent/agent.py)).
- **Notifications & Reminders:** Automated deadline/meeting/focus-block reminders, in-app notification bell, browser desktop alerts, and real SMTP email delivery (Gmail / any SMTP; local Mailpit bundled for dev).
- **Reports & Dashboards:** User day-ribbon dashboard, manager team view, project balance view, CSV (injection-guarded) and PDF exports, Prometheus `/api/metrics`, and `/api/health`.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite 5, Recharts, React Router |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Gunicorn + Uvicorn |
| Database | PostgreSQL 16 (Docker / Cloud), SQLite supported for quick local tests |
| AI / ML / NLP | scikit-learn, NumPy, joblib, spaCy (`en_core_web_sm` with rule fallback) |
| Ops & CI | Docker, Docker Compose, Nginx, Mailpit, Render Blueprint (`render.yaml`), GitHub Actions |

## Quick Start (Docker Compose)

```bash
cp .env.example .env      # set SECRET_KEY, POSTGRES_PASSWORD, optional SMTP & Google keys
docker compose up --build
```

- **Web App:** `http://localhost:8080`
- **Backend API docs (Swagger):** `http://localhost:8000/docs`
- **Health check:** `http://localhost:8080/api/health`
- **Prometheus metrics:** `http://localhost:8000/api/metrics`
- **Mailpit test inbox (local SMTP):** `http://localhost:8025`

### Demo Accounts

Seeded automatically while `SEED_DEMO=1` (password for all demo accounts: **`Demo@1234`**). Set `SEED_DEMO=0` for production use with real data.

- `admin@timeai.dev` (Admin)
- `maya@timeai.dev` (Manager)
- `arjun@timeai.dev` (Employee — healthy baseline)
- `priya@timeai.dev` (Employee — burnout pattern)
- `karthik@timeai.dev` (Employee — procrastination pattern)
- `divya@timeai.dev` (Employee — light history)

> Note: Automated emails skip synthetic `@timeai.dev` addresses when an external SMTP server is configured, so real inboxes do not receive bounce notifications. Register an account with your own email address to test real SMTP delivery via **Settings → Send test e-mail**.

## Run Locally Without Docker

```bash
# Backend
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api to :8000)
```

## Configuration (`.env`)

See [.env.example](.env.example) for all supported variables:
- `SECRET_KEY`, `POSTGRES_PASSWORD`, `CORS_ORIGINS`, `ACCESS_TOKEN_MINUTES`
- `SEED_DEMO`, `DEMO_TIMEZONE` (e.g. `Asia/Kolkata`)
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`
- `GOOGLE_API_KEY` (public calendars), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_SYNC_SECONDS`, `PUBLIC_BACKEND_URL`, `FRONTEND_URL`

Never commit `.env` (it is already listed in `.gitignore`).

## Cloud Deployment (Render)

A single-container production [Dockerfile](Dockerfile) and [render.yaml](render.yaml) Blueprint are included. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for step-by-step Render, Caddy/HTTPS, backup, and Google OAuth redirect setup.

## Testing & Validation

```bash
# Backend test suite (32 tests; SQLite or PostgreSQL via TEST_DATABASE_URL)
cd backend
pip install -r requirements-dev.txt
python -m pytest -q

# AI / ML model evaluation (regenerates docs/ML_VALIDATION.md)
python scripts/validate_models.py

# Concurrent read load test
python scripts/load_test.py http://localhost:8000 50 1000

# Frontend build & test suite (37 tests against a live seeded API)
cd frontend
npm ci && npm run build && npm test
```

## Documentation & Submission Reports

- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Testing & Validation Report](docs/VALIDATION_REPORT.md)
- [AI / ML Model Validation Report](docs/ML_VALIDATION.md)
- [Architecture & Database Schema](docs/ARCHITECTURE.md)
- [API Endpoints Reference](docs/API_ENDPOINTS.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Testing Guide](docs/TESTING.md)
- [Phase-wise Progress Report](docs/PROGRESS_REPORT.md)
- [User Stories](docs/USER_STORIES.md) & [Wireframes](docs/WIREFRAMES.md)
- [Final Submission Checklist](docs/FINAL_SUBMISSION.md)
- [Screenshots & Live Verification Proofs](docs/screenshots/)
