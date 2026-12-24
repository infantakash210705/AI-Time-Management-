# Architecture

## 1. System overview

```mermaid
flowchart LR
  subgraph Client
    UI[React SPA<br/>Vite + Recharts]
    MIC[Browser Web Speech API<br/>voice commands]
    AGENT[tracker-agent<br/>active-window sampler]
  end
  subgraph Server[FastAPI backend - stateless, N workers]
    API[REST API /api<br/>JWT + RBAC]
    SVC[Service layer]
    JOB[Background loop<br/>reminders + daily scans]
    subgraph AI[AI engine - scikit-learn + spaCy]
      SCH[Scheduler + meeting finder]
      ALO[Allocation optimiser]
      PRD[Productivity predictor]
      ANO[Anomaly detector]
      NLP[NLP parser + assistant]
      CAT[Activity categoriser]
      REC[Recommender]
    end
  end
  DB[(PostgreSQL)]
  SMTP[(SMTP / Mailpit)]
  GCAL[(Google Calendar - optional)]
  ICS[(ICS feed - Outlook / Apple / Google)]
  UI --> API
  MIC --> UI
  AGENT --> API
  API --> SVC --> AI
  SVC --> DB
  JOB --> SVC
  SVC --> SMTP
  SVC <--> GCAL
  SVC --> ICS
```

* **Stateless API** - all state is in PostgreSQL, so more workers/containers can be added behind the nginx proxy.
* **Service layer** (`backend/app/services`) holds all business logic and the AI engine; routers (`backend/app/routers`) are thin.
* Datetimes are stored as naive UTC and exposed as ISO strings ending in `Z`; working hours are interpreted in each user's own time zone.

## 2. Data flow examples

**"Plan my week"** - UI/voice -> `POST /api/ai/assistant` or `/api/schedule/auto` -> scheduler loads open tasks, the user's working hours, meetings/imported events (busy), the productivity model and the historical estimate accuracy -> writes `CalendarEvent(kind=task_block, source=ai)` rows -> UI re-renders the day ribbon / week grid. Existing AI blocks of the same tasks are replaced, never duplicated.

**Automatic time tracking** - agent samples the foreground window every 5 s -> merges identical samples -> `POST /api/time/auto/ingest` -> categoriser (known-app keyword layer, then TF-IDF + logistic regression) labels each segment, matches it to an open task by title overlap -> `TimeEntry(source=auto)` -> daily metrics, productivity model and anomaly detector see it on the next request.

**Alerts** - background loop (and `POST /api/ai/anomalies/scan`) -> `anomaly.scan` -> `Notification` rows for the user and, for warnings, for the manager (dedupe keys make it idempotent) -> bell, optional desktop notification and optional e-mail.

## 3. Database schema

```mermaid
erDiagram
  USER ||--o{ TASK : "assigned / created"
  USER ||--o{ TIME_ENTRY : logs
  USER ||--o{ CALENDAR_EVENT : owns
  USER ||--o{ DAILY_METRIC : "has per day"
  USER ||--o{ NOTIFICATION : receives
  USER ||--o{ PROJECT_MEMBER : "member of"
  USER |o--o{ USER : "manages"
  PROJECT ||--o{ TASK : contains
  PROJECT ||--o{ PROJECT_MEMBER : has
  PROJECT ||--o{ TIME_ENTRY : "time booked"
  TASK ||--o{ TIME_ENTRY : "tracked on"
  TASK ||--o{ CALENDAR_EVENT : "AI focus blocks"
  CALENDAR_EVENT ||--o{ EVENT_ATTENDEE : invites
  USER ||--o{ EVENT_ATTENDEE : attends
```

| Table | Key columns |
|---|---|
| `users` | email (unique), bcrypt hash, role, manager_id, time zone, work_start/end/days, lunch, focus_block_minutes, daily_hours_target, focus_period, notification prefs, ics_token, encrypted google_refresh_token |
| `projects`, `project_members` | name, owner, start/deadline, budget_hours, colour; membership |
| `tasks` | title, project, creator, assignee, status, priority 1-4, due_at, estimate_minutes, progress, ML category, started/completed_at |
| `calendar_events`, `event_attendees` | owner, start/end, kind (meeting, task_block, external, focus, break), source (local, ai, google, ics), fixed flag, external_id |
| `time_entries` | user, task, project, category, is_productive, start/end/duration, source (manual, timer, auto), focus_rating 1-5, app/window title, classifier confidence, user_corrected |
| `daily_metrics` | per user and day: tracked/productive/distraction/late-night/weekend minutes, task switches, tasks completed/due, average focus |
| `notifications` | kind, title, body, link, read, dedupe_key (unique per user) |
| `audit_logs` | user, action, detail, ip |

Indexes on every foreign key and on `(user, start)` / `(assignee, status)` access paths. The schema is created by SQLAlchemy at start-up; for later schema changes add Alembic migrations (not included).

## 4. AI engine

| Component | Technique | File |
|---|---|---|
| Task and meeting scheduling | Constraint-aware, score-driven placement (priority x deadline pressure ordering; slot score = predicted productivity + earliness + continuity; lunch, meetings, buffers, daily load cap; chunk splitting for fragmented days; self-check that conflicts = 0) | `services/scheduling.py` |
| Meeting finder | Intersects every attendee's working hours minus busy time; prefers slots that cost attendees the least predicted focus | `scheduling.find_meeting_slots` |
| Time allocation | Learns actual/estimated ratio per category from finished tasks, corrects estimates, shares weekly capacity by urgency, EDF deadline-feasibility check | `services/allocation.py` |
| Dynamic adjustment | Re-plan on demand (`/schedule/rebalance`), assistant, dashboard button | `scheduling.rebalance` |
| Productivity prediction | GradientBoostingRegressor on (hour, weekday, category) blended with a circadian prior; weight grows with data; 7x24 heat-map, high/low windows, 7-day forecast | `services/productivity.py` |
| Anomaly detection | Explainable rules (long days, late-night/weekend work, unstarted tasks near deadline, distraction share, deadline bunching, activity drop) + IsolationForest on daily history; burnout and procrastination risk scores 0-100 | `services/anomaly.py` |
| Recommendations | Rule engine over metrics -> named strategy (Pomodoro, time blocking, Eisenhower ...) + free/open-source tools | `services/recommendations.py` |
| NLP | spaCy (NER for people) + rule extraction of due date/time, priority, duration, project, assignee; ML category tagging; intent router for the assistant | `services/nlp.py`, `assistant.py` |
| Activity categoriser | Known-app keyword layer + TF-IDF (word + char n-grams) logistic regression; retrained from corrected entries | `services/categorizer.py` |

Validation results: `docs/ML_VALIDATION.md`.

## 5. Security design

* Passwords: bcrypt. Sessions: signed JWT (HS256, expiry configurable), purpose-typed tokens (access vs OAuth-state).
* RBAC in `deps.py`: employee < manager (own reports) < admin; every data endpoint checks ownership or team membership.
* Input validation with Pydantic (lengths, ranges, enums, HH:MM, time zones); parameterised SQL via SQLAlchemy.
* Login rate limit (10 attempts / 5 min per IP + e-mail), security headers on every response (HSTS over HTTPS), CORS allow-list.
* Google refresh tokens encrypted at rest (Fernet derived from `SECRET_KEY`); secret ICS feed URL can be rotated; CSV export neutralises formula injection.
* Privacy: `GET /users/me/export`, `DELETE /users/me`; audit log for sensitive actions.
* Transport security is provided by the reverse proxy (see `DEPLOYMENT.md`).

## 6. Scalability and performance

Stateless workers, DB connection pool, indexes, pagination limits, GZip, memoised model scores inside the scheduler, per-user model cache keyed by data signature, idempotent background jobs, PostgreSQL advisory lock for start-up. No load test was run; the next bottlenecks to expect are the per-request anomaly scan on dashboards (cache it or precompute nightly) and the in-process model cache (move to Redis if you run many workers).

## 7. Known limitations (honest list)

* Recurring ICS events (RRULE) are not expanded on import; one-off events are.
* Calendar sync with Google has not been run against live Google servers.
* The productivity model needs roughly 40 hour-buckets of tracked time before it leaves prior-only mode.
* Window capture in the tracker agent is OS-specific and could not be executed in the build sandbox.
* The sample data is synthetic; ML metrics describe the pipeline, not real-world accuracy.
