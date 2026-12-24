"""Pydantic request/response models. Datetimes are accepted as any ISO string and always returned as UTC ('Z')."""
import re
from datetime import date, datetime, timezone
from typing import Annotated, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, PlainSerializer, field_validator


def _to_naive_utc(v):
    if isinstance(v, str):
        v = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if isinstance(v, datetime) and v.tzinfo is not None:
        v = v.astimezone(timezone.utc).replace(tzinfo=None)
    return v


def _iso(v: datetime) -> str:
    return v.isoformat(timespec="seconds") + "Z"


UTCDT = Annotated[datetime, BeforeValidator(_to_naive_utc), PlainSerializer(_iso, return_type=str)]
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth / users ----------
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    timezone: str = "UTC"

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        name = v.strip()
        if not re.match(r"^[A-Za-z\s.'-]+$", name):
            raise ValueError("Full name must contain only letters and valid name characters (no numbers or symbols)")
        if len(re.sub(r"[^A-Za-z]", "", name)) < 2:
            raise ValueError("Full name must contain at least 2 letters")
        return name

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must contain at least one letter and one number")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserBrief(ORM):
    id: int
    full_name: str
    email: str
    role: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    manager_id: Optional[int] = None
    is_active: bool
    job_title: str = ""
    department: str = ""
    timezone: str
    work_start: str
    work_end: str
    work_days: str
    lunch_start: str
    lunch_minutes: int
    focus_block_minutes: int
    daily_hours_target: float
    focus_period: str
    email_notifications: bool
    created_at: UTCDT


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=120)
    job_title: Optional[str] = Field(None, max_length=120)
    department: Optional[str] = Field(None, max_length=120)
    timezone: Optional[str] = None
    work_start: Optional[str] = None
    work_end: Optional[str] = None
    work_days: Optional[str] = None
    lunch_start: Optional[str] = None
    lunch_minutes: Optional[int] = Field(None, ge=0, le=180)
    focus_block_minutes: Optional[int] = Field(None, ge=25, le=120)
    daily_hours_target: Optional[float] = Field(None, ge=1, le=14)
    focus_period: Optional[str] = None
    email_notifications: Optional[bool] = None

    @field_validator("work_start", "work_end", "lunch_start")
    @classmethod
    def _hhmm(cls, v):
        if v is not None and not HHMM.match(v):
            raise ValueError("use HH:MM (24h)")
        return v

    @field_validator("work_days")
    @classmethod
    def _days(cls, v):
        if v is not None and not re.match(r"^[0-6](,[0-6])*$", v):
            raise ValueError("comma separated weekday numbers 0-6 (Mon=0)")
        return v

    @field_validator("focus_period")
    @classmethod
    def _fp(cls, v):
        if v is not None and v not in ("auto", "morning", "afternoon", "evening"):
            raise ValueError("auto|morning|afternoon|evening")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is not None:
            from zoneinfo import ZoneInfo
            try:
                ZoneInfo(v)
            except Exception:
                raise ValueError("unknown timezone")
        return v


class AdminUserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str
    role: str = "employee"
    manager_id: Optional[int] = None


class AdminUserUpdate(BaseModel):
    role: Optional[str] = None
    manager_id: Optional[int] = None
    is_active: Optional[bool] = None
    full_name: Optional[str] = None

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        if v is not None and v not in ("employee", "manager", "admin"):
            raise ValueError("role must be employee, manager or admin")
        return v


# ---------- projects / tasks ----------
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    start_date: Optional[date] = None
    deadline: Optional[date] = None
    budget_hours: Optional[float] = Field(None, ge=0)
    color: str = Field("#0B5D5B", pattern=r"^#[0-9a-fA-F]{6}$")
    member_ids: list[int] = []


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[date] = None
    deadline: Optional[date] = None
    budget_hours: Optional[float] = None
    color: Optional[str] = None
    member_ids: Optional[list[int]] = None


class ProjectOut(ORM):
    id: int
    name: str
    description: str
    owner_id: int
    status: str
    start_date: Optional[date] = None
    deadline: Optional[date] = None
    budget_hours: Optional[float] = None
    color: str
    member_ids: list[int] = []
    task_count: int = 0
    done_count: int = 0


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    project_id: Optional[int] = None
    assignee_id: Optional[int] = None
    priority: int = Field(2, ge=1, le=4)
    due_at: Optional[UTCDT] = None
    estimate_minutes: int = Field(60, ge=5, le=60 * 80)
    category: Optional[str] = None
    tags: str = ""


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=300)
    description: Optional[str] = None
    project_id: Optional[int] = None
    assignee_id: Optional[int] = None
    status: Optional[str] = None
    priority: Optional[int] = Field(None, ge=1, le=4)
    due_at: Optional[UTCDT] = None
    clear_due: bool = False
    estimate_minutes: Optional[int] = Field(None, ge=5, le=60 * 80)
    progress: Optional[int] = Field(None, ge=0, le=100)
    category: Optional[str] = None
    tags: Optional[str] = None

    @field_validator("status")
    @classmethod
    def _st(cls, v):
        if v is not None and v not in ("todo", "in_progress", "done"):
            raise ValueError("status must be todo, in_progress or done")
        return v


class TaskOut(ORM):
    id: int
    title: str
    description: str
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    creator_id: int
    assignee_id: int
    assignee_name: str = ""
    status: str
    priority: int
    due_at: Optional[UTCDT] = None
    estimate_minutes: int
    progress: int
    category: str
    tags: str
    tracked_minutes: int = 0
    overdue: bool = False
    started_at: Optional[UTCDT] = None
    completed_at: Optional[UTCDT] = None
    created_at: UTCDT


# ---------- calendar ----------
class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    start: UTCDT
    end: UTCDT
    kind: str = "meeting"
    location: str = ""
    attendee_ids: list[int] = []
    task_id: Optional[int] = None


class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    start: Optional[UTCDT] = None
    end: Optional[UTCDT] = None
    location: Optional[str] = None
    attendee_ids: Optional[list[int]] = None


class EventOut(ORM):
    id: int
    owner_id: int
    title: str
    description: str
    start: UTCDT
    end: UTCDT
    kind: str
    task_id: Optional[int] = None
    source: str
    location: str
    fixed: bool
    attendee_ids: list[int] = []


class AutoScheduleIn(BaseModel):
    horizon_days: int = Field(7, ge=1, le=30)
    task_ids: Optional[list[int]] = None
    replace: bool = True


class MeetingSlotsIn(BaseModel):
    attendee_ids: list[int] = Field(min_length=1)
    duration_minutes: int = Field(30, ge=10, le=480)
    window_start: Optional[UTCDT] = None
    window_end: Optional[UTCDT] = None
    count: int = Field(5, ge=1, le=15)


class MeetingBookIn(BaseModel):
    title: str
    description: str = ""
    attendee_ids: list[int]
    start: UTCDT
    end: UTCDT
    location: str = ""


# ---------- time tracking ----------
class TimerStartIn(BaseModel):
    task_id: Optional[int] = None
    description: str = ""
    category: Optional[str] = None


class TimerStopIn(BaseModel):
    focus_rating: Optional[int] = Field(None, ge=1, le=5)


class TimeEntryIn(BaseModel):
    task_id: Optional[int] = None
    description: str = ""
    category: Optional[str] = None
    start: UTCDT
    end: UTCDT
    focus_rating: Optional[int] = Field(None, ge=1, le=5)


class TimeEntryUpdate(BaseModel):
    description: Optional[str] = None
    category: Optional[str] = None
    task_id: Optional[int] = None
    start: Optional[UTCDT] = None
    end: Optional[UTCDT] = None
    focus_rating: Optional[int] = Field(None, ge=1, le=5)


class TimeEntryOut(ORM):
    id: int
    user_id: int
    task_id: Optional[int] = None
    task_title: Optional[str] = None
    project_id: Optional[int] = None
    description: str
    category: str
    is_productive: bool
    start: UTCDT
    end: Optional[UTCDT] = None
    duration_seconds: int
    source: str
    focus_rating: Optional[int] = None
    app_name: str = ""
    window_title: str = ""
    confidence: Optional[float] = None


class ActivityIn(BaseModel):
    app_name: str = ""
    window_title: str = ""
    start: UTCDT
    end: UTCDT


class IngestIn(BaseModel):
    activities: list[ActivityIn] = Field(max_length=500)


class NotificationOut(ORM):
    id: int
    kind: str
    title: str
    body: str
    link: str
    read: bool
    created_at: UTCDT


class NLPIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)


TokenOut.model_rebuild()
