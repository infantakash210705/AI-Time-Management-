"""Relational schema (PostgreSQL in production, SQLite supported for tests/dev)."""
from __future__ import annotations

import secrets
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    """Naive UTC 'now' – every datetime in the DB is stored as naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


ROLES = ("employee", "manager", "admin")
TASK_STATUSES = ("todo", "in_progress", "done")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="employee", index=True)
    manager_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    job_title: Mapped[str] = mapped_column(String(120), default="")
    department: Mapped[str] = mapped_column(String(120), default="")
    # preferences + work schedule
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    work_start: Mapped[str] = mapped_column(String(5), default="09:00")
    work_end: Mapped[str] = mapped_column(String(5), default="18:00")
    work_days: Mapped[str] = mapped_column(String(20), default="0,1,2,3,4")  # Monday=0
    lunch_start: Mapped[str] = mapped_column(String(5), default="13:00")
    lunch_minutes: Mapped[int] = mapped_column(Integer, default=45)
    focus_block_minutes: Mapped[int] = mapped_column(Integer, default=50)
    daily_hours_target: Mapped[float] = mapped_column(Float, default=6.0)
    focus_period: Mapped[str] = mapped_column(String(12), default="auto")  # auto|morning|afternoon|evening
    email_notifications: Mapped[bool] = mapped_column(Boolean, default=True)
    ics_token: Mapped[str] = mapped_column(String(64), unique=True, default=lambda: secrets.token_urlsafe(24))
    google_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Fernet-encrypted
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|archived
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    deadline: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    budget_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    color: Mapped[str] = mapped_column(String(9), default="#0B5D5B")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (Index("ix_tasks_assignee_status", "assignee_id", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assignee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="todo", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=2)  # 1 low .. 4 urgent
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    estimate_minutes: Mapped[int] = mapped_column(Integer, default=60)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    category: Mapped[str] = mapped_column(String(40), default="Other")  # AI-tagged
    tags: Mapped[str] = mapped_column(String(300), default="")
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    assignee: Mapped[User] = relationship("User", foreign_keys=[assignee_id], lazy="joined")
    project: Mapped[Optional[Project]] = relationship("Project", foreign_keys=[project_id], lazy="joined")


class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    __table_args__ = (Index("ix_events_owner_start", "owner_id", "start"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    start: Mapped[datetime] = mapped_column(DateTime, index=True)
    end: Mapped[datetime] = mapped_column(DateTime)
    kind: Mapped[str] = mapped_column(String(20), default="meeting")  # meeting|task_block|external|focus|break
    task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(20), default="local")  # local|ai|google|ics
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    location: Mapped[str] = mapped_column(String(200), default="")
    fixed: Mapped[bool] = mapped_column(Boolean, default=True)  # AI may move non-fixed blocks
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class EventAttendee(Base):
    __tablename__ = "event_attendees"
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("calendar_events.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="invited")


class TimeEntry(Base):
    __tablename__ = "time_entries"
    __table_args__ = (Index("ix_time_user_start", "user_id", "start"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    task_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    description: Mapped[str] = mapped_column(String(400), default="")
    category: Mapped[str] = mapped_column(String(40), default="Other")
    is_productive: Mapped[bool] = mapped_column(Boolean, default=True)
    start: Mapped[datetime] = mapped_column(DateTime)
    end: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # manual|timer|auto
    focus_rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1..5 self-rated
    app_name: Mapped[str] = mapped_column(String(120), default="")
    window_title: Mapped[str] = mapped_column(String(300), default="")
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # ML categoriser confidence
    user_corrected: Mapped[bool] = mapped_column(Boolean, default=False)  # feedback for model retraining
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DailyMetric(Base):
    """Historical, per-user, per-day aggregates (productivity data + input for anomaly detection)."""
    __tablename__ = "daily_metrics"
    __table_args__ = (UniqueConstraint("user_id", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    tracked_minutes: Mapped[float] = mapped_column(Float, default=0)
    productive_minutes: Mapped[float] = mapped_column(Float, default=0)
    distraction_minutes: Mapped[float] = mapped_column(Float, default=0)
    late_night_minutes: Mapped[float] = mapped_column(Float, default=0)
    weekend_minutes: Mapped[float] = mapped_column(Float, default=0)
    task_switches: Mapped[int] = mapped_column(Integer, default=0)
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    tasks_due: Mapped[int] = mapped_column(Integer, default=0)
    avg_focus: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="system")  # deadline|meeting|task|alert|system
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String(200), default="")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str] = mapped_column(String(400), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
