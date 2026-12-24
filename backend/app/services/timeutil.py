"""Time helpers: time zones, working windows and interval arithmetic (all naive-UTC)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..models import User

Interval = tuple[datetime, datetime]


def tz_of(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def to_local(dt: datetime, tz: ZoneInfo) -> datetime:
    return dt.replace(tzinfo=timezone.utc).astimezone(tz)


def local_to_utc(local_dt: datetime, tz: ZoneInfo) -> datetime:
    return local_dt.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)


def parse_hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def work_days_of(user: User) -> set[int]:
    return {int(x) for x in (user.work_days or "0,1,2,3,4").split(",") if x != ""}


def work_windows(user: User, start: datetime, end: datetime) -> list[Interval]:
    """Working-hour windows (minus lunch) intersecting [start, end), as naive UTC intervals."""
    tz = tz_of(user)
    days = work_days_of(user)
    ws, we, ls = parse_hhmm(user.work_start), parse_hhmm(user.work_end), parse_hhmm(user.lunch_start)
    out: list[Interval] = []
    d = to_local(start, tz).date() - timedelta(days=1)
    last = to_local(end, tz).date() + timedelta(days=1)
    while d <= last:
        if d.weekday() in days:
            a = datetime.combine(d, ws)
            b = datetime.combine(d, we)
            segs = [(a, b)]
            if user.lunch_minutes > 0:
                l0 = datetime.combine(d, ls)
                l1 = l0 + timedelta(minutes=user.lunch_minutes)
                if a < l0 < b:
                    segs = [(a, l0), (min(l1, b), b)]
            for s, e in segs:
                s_utc, e_utc = local_to_utc(s, tz), local_to_utc(e, tz)
                s_utc, e_utc = max(s_utc, start), min(e_utc, end)
                if e_utc > s_utc:
                    out.append((s_utc, e_utc))
        d += timedelta(days=1)
    return out


def merge(intervals: list[Interval]) -> list[Interval]:
    out: list[Interval] = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def subtract(free: list[Interval], busy: list[Interval]) -> list[Interval]:
    busy = merge(busy)
    result: list[Interval] = []
    for fs, fe in free:
        cur = fs
        for bs, be in busy:
            if be <= cur or bs >= fe:
                continue
            if bs > cur:
                result.append((cur, bs))
            cur = max(cur, be)
            if cur >= fe:
                break
        if cur < fe:
            result.append((cur, fe))
    return result


def intersect(a: list[Interval], b: list[Interval]) -> list[Interval]:
    out: list[Interval] = []
    i = j = 0
    a, b = sorted(a), sorted(b)
    while i < len(a) and j < len(b):
        s, e = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if e > s:
            out.append((s, e))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def ceil_to(dt: datetime, minutes: int = 15) -> datetime:
    dt = dt.replace(second=0, microsecond=0)
    extra = (minutes - dt.minute % minutes) % minutes
    return dt + timedelta(minutes=extra)


def overlaps(a: Interval, b: Interval) -> bool:
    return a[0] < b[1] and b[0] < a[1]
