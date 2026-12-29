# Testing and validation report (29 December 2026)

Environment: Linux, 1 CPU, about 3 GB RAM, Python 3.12, PostgreSQL 16, seeded synthetic demo data.

## Automated tests
| Check | Result |
|---|---|
| Backend tests, SQLite | 32 / 32 passed |
| Backend tests, PostgreSQL 16 | 32 / 32 passed |
| Frontend unit + page render tests against the live API | 37 / 37 passed |
| Frontend production build | succeeded |
| SMTP send over a local test server | delivered |

## Browser layout check (headless Chromium)
8 signed-in pages at 1366x768 and 390x844: no horizontal overflow and no page errors after fixes.
Two mobile overflows (dashboard, planner) were found and fixed. Images are in `docs/screenshots/`.

## Load test
`backend/scripts/load_test.py`, gunicorn with 2 workers, 1,000 authenticated read requests per run, client and server on the same machine.

| Concurrency | Requests | Req/s | p50 ms | p95 ms | p99 ms | Errors |
|---|---|---|---|---|---|---|
| 10 | 1000 | 221 | 36 | 89 | 134 | 0 |
| 50 | 1000 | 183 | 193 | 722 | 1145 | 0 |
| 100 | 1000 | 209 | 324 | 1301 | 2048 | 0 |

Throughput stays near 200 req/s, so latency rises with concurrency. Write-heavy and AI endpoints were not load tested, nor was the cloud deployment.

## AI / ML
See `ML_VALIDATION.md`. All data is synthetic or developer-written; this is **not** real-world validation.

## Security
| Item | Status |
|---|---|
| bcrypt passwords, JWT expiry, role checks, login rate limit, encrypted Google refresh token | implemented |
| Security headers; HSTS when the app sees HTTPS | implemented |
| `npm audit --omit=dev` | 0 vulnerabilities (react-router-dom upgraded) |
| `npm audit` including build/test tools | dev-only findings remain (Vite / Vitest chain) |
| `pip-audit` | 1 finding: pillow 13.0.0 (CVE-2026-137940), installed through reportlab; upgrade when a fix is listed |
| HTTPS certificate and data in transit on the public site | **PASS** (29 Dec 2026): `https://timeai-xmcj.onrender.com` serves HTTP 200 with `strict-transport-security: max-age=31536000; includeSubDomains`, `x-content-type-options: nosniff`, `x-frame-options: DENY`, `referrer-policy: no-referrer`, `permissions-policy: geolocation=(), camera=()`, `cache-control: no-store` on `/api/*` |

Known limits: the login limiter is per worker and in memory; the demo password is public, so demo data must stay fake.

## Pending / Live verification checklist (user accounts & devices)
| Test | Expected | Result | Evidence |
|---|---|---|---|
| `docker compose up --build` | all services start, app on :8080 | **PASS** (29 Dec 2026): backend, db (postgres:16), mailpit all healthy; frontend serving `:8080` | [proof-docker-compose-ps.png](screenshots/proof-docker-compose-ps.png) |
| Gmail SMTP: Settings > Send test e-mail | message arrives | **PASS** (29 Dec 2026): `[TimeAI] Test e-mail` delivered cleanly to Gmail inbox via `smtp.gmail.com:587` (TLS); synthetic `@timeai.dev` demo alerts are now skipped on external SMTP to avoid bounces | [proof-smtp-gmail-delivered.png](screenshots/proof-smtp-gmail-delivered.png) |
| Google Calendar: OAuth connect & live sync | OAuth connects and Sync now succeeds | **PASS** (29 Dec 2026): OAuth callback connected (`?google=connected`) on **both** local Docker Compose and live Render HTTPS (`https://timeai-xmcj.onrender.com`), and `Sync now` succeeded (`Pushed 0 events, imported 0.` on new account with no prior events) | [proof-google-connected.png](screenshots/proof-google-connected.png), [proof-google-sync-and-voice.png](screenshots/proof-google-sync-and-voice.png), [proof-render-google-connected.png](screenshots/proof-render-google-connected.png) |
| Voice command in browser with microphone | command is transcribed and executed | **PASS** (29 Dec 2026): spoken commands created `'Demo task Test'` and `'Demo Task Add'` via Web Speech API + NLP assistant | [proof-voice-task-created.png](screenshots/proof-voice-task-created.png), [proof-google-sync-and-voice.png](screenshots/proof-google-sync-and-voice.png) |
| Public cloud URL, `/api/health` | status ok over HTTPS | **PASS** (29 Dec 2026): `https://timeai-xmcj.onrender.com/api/health` returned HTTP 200 `{"status":"ok","database":"up","version":"1.0.0"}` over HTTPS with HSTS + security headers (`server-timing: app;dur=6`) | [proof-render-live.png](screenshots/proof-render-live.png) |
| Phone browser check | pages usable on real device | Verified in headless mobile Chromium (390x844, 9 screenshots); quick manual check on physical phone recommended | `docs/screenshots/mobile-*.jpg` |
