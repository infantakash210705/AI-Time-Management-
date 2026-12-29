"""Central configuration. Every value comes from environment variables (see ../.env.example)."""
import base64
import hashlib
import os


class Settings:
    def __init__(self) -> None:
        e = os.environ.get
        self.database_url = e("DATABASE_URL", "sqlite:///./timeai_dev.db")
        for old in ("postgres://", "postgresql://"):  # cloud hosts hand out these forms
            if self.database_url.startswith(old):
                self.database_url = "postgresql+psycopg2://" + self.database_url[len(old):]
        self.secret_key = e("SECRET_KEY", "dev-only-secret-change-me-in-production-0123456789")
        self.access_token_minutes = int(e("ACCESS_TOKEN_MINUTES", "720"))
        self.cors_origins = [o.strip() for o in e("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",") if o.strip()]
        self.seed_demo = e("SEED_DEMO", "1") == "1"
        self.demo_timezone = e("DEMO_TIMEZONE", "UTC")
        self.testing = e("TESTING", "0") == "1"
        self.background_jobs = e("BACKGROUND_JOBS", "1") == "1"  # set 0 on extra replicas; jobs are idempotent either way
        self.model_dir = e("MODEL_DIR", "./models")
        self.reminder_interval_seconds = int(e("REMINDER_INTERVAL_SECONDS", "60"))
        # e-mail (optional, any free SMTP server; docker-compose ships Mailpit for local testing)
        self.smtp_host = e("SMTP_HOST", "")
        self.smtp_port = int(e("SMTP_PORT", "1025"))
        self.smtp_user = e("SMTP_USER", "")
        self.smtp_password = e("SMTP_PASSWORD", "")
        self.smtp_from = e("SMTP_FROM", "timeai@localhost")
        # Google Calendar (optional). API key = read public calendars; client id/secret = full two-way sync.
        self.google_api_key = e("GOOGLE_API_KEY", "")
        self.google_client_id = e("GOOGLE_CLIENT_ID", "")
        self.google_client_secret = e("GOOGLE_CLIENT_SECRET", "")
        self.google_sync_seconds = int(e("GOOGLE_SYNC_SECONDS", "300"))  # 0 = manual sync only
        self.static_dir = e("STATIC_DIR", "")  # built frontend, for single-container cloud deploys
        self.public_backend_url = e("PUBLIC_BACKEND_URL", "http://localhost:8000").rstrip("/")
        self.frontend_url = e("FRONTEND_URL", "http://localhost:5173").rstrip("/")

    @property
    def fernet_key(self) -> bytes:
        return base64.urlsafe_b64encode(hashlib.sha256(self.secret_key.encode()).digest())


settings = Settings()
