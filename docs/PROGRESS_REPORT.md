# Phase-wise progress report

The work was delivered in **three phases** (your request: finish in under three phases without dragging the task out). This report shows how evenly the effort and the verification were balanced, using measured figures rather than estimates of hours. The same breakdown is available inside the app (**Requirements** and **Project balance** pages).

## Balance at a glance

| | Phase 1 - Foundation | Phase 2 - AI engine | Phase 3 - Experience, security, ops, docs |
|---|---|---|---|
| Scope | users, RBAC, tasks, projects, calendar + ICS, time tracking, reminders, reports, schema | scheduling, meeting finder, allocation, productivity prediction, anomaly detection, NLP + assistant, auto-tracking + categoriser, recommendations, demo personas | React UI (12 pages), voice, dashboards, balance page, security hardening, Docker, CI, monitoring, tests, docs |
| Requirement items | 24 (22 done, 2 ready) | 20 (20 done) | 13 (10 done, 3 ready) |
| Main code | models, schemas, deps, security, routers, taskops, timeops, ics, reports | services/scheduling, allocation, productivity, anomaly, nlp, assistant, categorizer, recommendations, seed | frontend/src, tracker-agent, Dockerfiles, compose, CI, docs |
| Verified by | pytest API tests | pytest AI tests + scripts/validate_models.py | UI render tests, PostgreSQL and multi-worker runs, clock-robustness runs |

Totals: **57 requirement items - 52 done, 5 ready-but-need-your-setup** (Google live sync, SMTP delivery, HTTPS domain, cloud deployment, Docker compose execution). About 4359 lines of backend code, 671 of backend tests/scripts, 1468 of frontend code, 212 for the tracker agent, 99 files in total, 73 API endpoints.

## Verification log (commands actually run)

| Check | Result |
|---|---|
| `pytest` on SQLite | 29 passed |
| `pytest` on PostgreSQL 16 (`TEST_DATABASE_URL`) | 29 passed |
| `pytest` under frozen clocks (real clock, Sun 22:00, Sat 10:00, Wed 18:30, 2027-02-03 08:00) | 29 passed on each; after the last code change Sun 22:00 and Wed 18:30 were re-run: 29 passed |
| `gunicorn -w 2 -k uvicorn.workers.UvicornWorker` on PostgreSQL, demo seeding | started cleanly, 6 users created once, login + anomaly scan + auto-schedule OK, 0 error lines in the log |
| Frontend `vite build` | succeeds |
| Frontend `vitest` (5 unit + 32 pages x roles against the live seeded API) | 37 passed |
| `scripts/validate_models.py` | see [ML_VALIDATION.md](ML_VALIDATION.md): categoriser 67.8% cross-validated; productivity model R2 0.60 / 0.72 / 0.87 vs 0.42 / 0.64 / -0.20 for the prior alone; anomaly detection 4/4 personas; scheduler +21% / +6% / +8% predicted-productivity over naive placement with 0 conflicts and 0 deadline violations |
| Not run | Docker compose, GitHub Actions, live Google Calendar, real SMTP, microphone voice input, OS window capture, any browser/visual check, any load test |

## Problems the verification caught - and what was changed
1. **Categoriser was weak**: cross-validated accuracy was only about 46% on the first seed set. Added a known-app/site/file-type keyword layer in front of the model and about 150 more distinct training phrases (now 67.8% cross-validated); fixed a file-extension matching bug found while testing it.
2. **Anomaly baselines were wrong**: the in-progress day and non-working days made a healthy user look disengaged. Averages now use completed working days only.
3. **Deadline blind spot**: workload "utilisation" looked fine while deadlines were impossible. Added an earliest-deadline-first feasibility check against real free capacity.
4. **Scheduler fragmentation**: the end-to-end test showed a 2-hour task could stay partly unscheduled even when enough total time was free. Chunks are now split into smaller pieces when no contiguous slot fits.
5. **Assistant**: "schedule a meeting tomorrow" failed on a non-working day (now falls back to the nearest slot); a regex missed the word "productive".
6. **Tests that depended on the calendar date** were rewritten to be date-relative and then run under several frozen clocks; the UI tests reuse one login per persona because the login rate limiter (working as designed) blocked repeated logins.
7. **Multi-worker start-up race** (schema creation and demo seeding in each worker) fixed with a PostgreSQL advisory lock and verified with two gunicorn workers.

## What you need to do (cannot be done for you)
1. `cp .env.example .env`, set `SECRET_KEY` and `POSTGRES_PASSWORD`, add your Google API key / OAuth client if you want Google.
2. `docker compose up --build` and look through every page once (nobody has seen the screens in a real browser yet).
3. Point SMTP at a real server if you want real e-mail; add a domain + Caddy for HTTPS; deploy to the host of your choice.
4. Run `tracker-agent/agent.py --dry-run --verbose` on your own computer before trusting it.
