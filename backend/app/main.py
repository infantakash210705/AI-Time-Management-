"""TimeAI - AI-powered Time Management System (FastAPI)."""
import asyncio
import logging
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.concurrency import run_in_threadpool
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import select, text

from .config import settings
from .database import Base, SessionLocal, engine
from .models import User
from .routers import admin, ai, auth, balance, calendar, integrations, notifications, projects, reports, tasks, timetrack, users

logging.basicConfig(level=logging.INFO, format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("timeai")

REQS = Counter("timeai_http_requests_total", "HTTP requests", ["method", "route", "status"])
LAT = Histogram("timeai_http_request_seconds", "Request latency", ["route"])


def background_tick() -> None:
    """Reminders every tick; anomaly scans (with user + manager alerts) once per day."""
    from .services import anomaly, google, reminders
    with SessionLocal() as db:
        n = reminders.generate_reminders(db)
        today = date.today()
        if getattr(background_tick, "last_scan", None) != today:
            for u in db.scalars(select(User).where(User.is_active.is_(True))):
                anomaly.scan(db, u, notify_users=True)
            background_tick.last_scan = today
        if n:
            log.info("reminders created: %s", n)
        every = settings.google_sync_seconds
        last_sync = getattr(background_tick, "last_sync", None)
        if every and (last_sync is None or time.monotonic() - last_sync >= every):
            background_tick.last_sync = time.monotonic()
            google.sync_all(db)


async def loop():
    while True:
        await asyncio.sleep(settings.reminder_interval_seconds)
        try:
            await run_in_threadpool(background_tick)
        except Exception:  # keep the loop alive
            log.exception("background job failed")


@contextmanager
def startup_lock():
    """Several gunicorn workers start at once: serialise schema creation / seeding with a PostgreSQL advisory lock."""
    if engine.dialect.name != "postgresql":
        yield
        return
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(7351842)"))
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(7351842)"))
            conn.commit()


def init_db() -> None:
    with startup_lock():
        Base.metadata.create_all(engine)
        if settings.seed_demo and not settings.testing:
            from .services.seed import seed_demo
            with SessionLocal() as db:
                res = seed_demo(db, 56, settings.demo_timezone)
                if res.get("seeded"):
                    log.info("demo data created (login password: %s)", res["password"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(init_db)
    task = None if (settings.testing or not settings.background_jobs) else asyncio.create_task(loop())
    yield
    if task:
        task.cancel()


app = FastAPI(title="TimeAI - Time Management System using AI", version="1.0.0", lifespan=lifespan,
              description="Task & calendar management with AI scheduling, productivity prediction, anomaly detection, NLP/voice commands and automatic time tracking.")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def observe(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        resp: Response = await call_next(request)
    except Exception:
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        resp = JSONResponse({"detail": "Internal server error"}, status_code=500)
    route = request.scope.get("route")
    label = getattr(route, "path", "unmatched")
    dt = time.perf_counter() - t0
    REQS.labels(request.method, label, resp.status_code).inc()
    LAT.labels(label).observe(dt)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                         "Permissions-Policy": "geolocation=(), camera=()", "Cache-Control": "no-store" if request.url.path.startswith("/api") else "public",
                         "Server-Timing": f"app;dur={dt * 1000:.0f}"})
    if request.url.scheme == "https":
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


for r in (auth, users, admin, projects, tasks, calendar, timetrack, notifications, ai, reports, balance, integrations):
    app.include_router(r.router, prefix="/api")


@app.get("/api/health", tags=["ops"])
def health():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        return {"status": "ok", "database": "up", "version": app.version}
    except Exception:
        return JSONResponse({"status": "degraded", "database": "down"}, status_code=503)


@app.get("/api/metrics", tags=["ops"], include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


if settings.static_dir:  # single-container deploy: the API also serves the built web app
    root = Path(settings.static_dir).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        f = (root / path).resolve()
        return FileResponse(f if f.is_file() and f.is_relative_to(root) else root / "index.html")
