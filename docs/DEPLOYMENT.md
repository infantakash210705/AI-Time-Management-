# Deployment guide (all free / open source tooling)

## 1. One-command run (Docker)
```bash
cp .env.example .env        # set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build   # first build downloads the spaCy model, ~3-6 min
```
* App: http://localhost:8080 (nginx serves the UI and proxies `/api` to the backend)
* API docs: http://localhost:8000/docs - health: `/api/health` - metrics: `/api/metrics`
* E-mail test inbox (Mailpit): http://localhost:8025
* Demo accounts (password `Demo@1234`) exist while `SEED_DEMO=1`; set `SEED_DEMO=0` before real use.
> The compose file and Dockerfiles were written and reviewed but **not executed in the build sandbox** (no Docker there). The same stack was verified without Docker: PostgreSQL 16 + 2 gunicorn workers + the built frontend tests (see PROGRESS_REPORT.md). If a build step fails on your machine, `docker compose logs backend` shows why.

## 2. Run without Docker
```bash
# database (any PostgreSQL 14+; SQLite also works for a quick try if you leave DATABASE_URL unset)
export DATABASE_URL=postgresql+psycopg2://timeai:timeai@localhost:5432/timeai
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"   # optional, enables name recognition
uvicorn app.main:app --reload --port 8000
# new terminal
cd frontend && npm install && npm run dev      # http://localhost:5173 (proxies /api to :8000)
```

## 3. HTTPS (secure transmission)
Put Caddy (free, automatic Let's Encrypt certificates) in front of the compose stack:
```
# Caddyfile
timeai.example.com {
    reverse_proxy localhost:8080
}
```
Then set `PUBLIC_BACKEND_URL=https://timeai.example.com`, `FRONTEND_URL=https://timeai.example.com` and add that origin to `CORS_ORIGINS`. The backend already sends HSTS when it sees HTTPS.

## 4. Cloud hosting
The project is cloud-agnostic: any machine that runs Docker works (AWS EC2/Lightsail, Google Compute Engine, Azure VM, Oracle Cloud, a VPS). Free tiers and their terms change - check each provider's current always-free / trial offer. Typical path: create a small Linux VM, install Docker, copy the project, `docker compose up -d --build`, add Caddy. For a managed database use the provider's PostgreSQL service and set `DATABASE_URL`; remove the `db` service from compose.

## 5. Operations
* **Backups**: `docker compose exec db pg_dump -U timeai timeai > backup.sql` (cron it daily); restore with `psql`.
* **Monitoring**: scrape `/api/metrics` with Prometheus (counters `timeai_http_requests_total`, histogram `timeai_http_request_seconds`); logs are JSON on stdout.
* **Scaling**: raise `-w` in the backend Dockerfile, or run several backend containers behind the nginx upstream; set `BACKGROUND_JOBS=0` on all but one (optional - jobs are idempotent).
* **Model improvement**: Admin > Retrain models (or `POST /api/admin/retrain-models`) after users have corrected entries. Models are stored in the `models` volume.
* **Updates**: `git pull && docker compose up -d --build`. Schema changes after v1 should use Alembic migrations (not bundled).
* **Secrets**: never commit `.env`; rotate `SECRET_KEY` only with the knowledge that it invalidates sessions and stored Google tokens.

## 6. Google Calendar (optional, free)
1. Google Cloud Console -> create a project -> enable **Google Calendar API**.
2. *Read public calendars*: Credentials -> Create API key -> put it in `GOOGLE_API_KEY`. (An API key alone cannot write to a calendar - Google requires OAuth for that.)
3. *Two-way sync*: Credentials -> OAuth client ID (Web application) -> authorised redirect URI `http://localhost:8080/api/integrations/google/callback` (use your https URL in production) -> put `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` in `.env`. While the OAuth consent screen is in "Testing", add yourself as a test user.
4. Restart the backend, open Settings > Calendar integrations > Connect Google.
The default, key-free route (ICS subscription URL) works with Google, Outlook and Apple without any of this.

## Cloud deployment on Render (single public URL)
1. Push this folder to GitHub (never commit `.env`).
2. In Render: New > Blueprint > choose the repository (`render.yaml`). Check current free-plan limits first.
3. After the first deploy, set `PUBLIC_BACKEND_URL` and `FRONTEND_URL` to the public URL and redeploy.
4. Google: add `<public URL>/api/integrations/google/callback` as a redirect URI.
5. E-mail: set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASSWORD` (app password), `SMTP_FROM`.
   Some free hosts block outgoing SMTP ports; if the test e-mail fails there, check the host's policy.
6. Open `<URL>/api/health`, then run the pending tests in VALIDATION_REPORT.md.
