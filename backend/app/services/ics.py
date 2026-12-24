"""iCalendar (.ics) import/export - the free, universal calendar integration (Google, Outlook, Apple, Thunderbird)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from icalendar import Calendar, Event, vText


def export_ics(events, name: str = "TimeAI") -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//TimeAI//Time Management System//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", name)
    for e in events:
        ev = Event()
        ev.add("uid", f"timeai-{e.id}@timeai")
        ev.add("summary", e.title)
        ev.add("dtstart", e.start.replace(tzinfo=timezone.utc))
        ev.add("dtend", e.end.replace(tzinfo=timezone.utc))
        ev.add("dtstamp", datetime.now(timezone.utc))
        if e.description:
            ev.add("description", e.description)
        if e.location:
            ev["location"] = vText(e.location)
        ev.add("categories", [e.kind])
        cal.add_component(ev)
    return cal.to_ical()


def _norm(v) -> datetime:
    d = v.dt if hasattr(v, "dt") else v
    if isinstance(d, datetime):
        if d.tzinfo is not None:
            d = d.astimezone(timezone.utc).replace(tzinfo=None)
        return d
    if isinstance(d, date):
        return datetime(d.year, d.month, d.day)
    raise ValueError("bad date")


def parse_ics(data: bytes | str) -> list[dict]:
    cal = Calendar.from_ical(data)
    out = []
    for comp in cal.walk("VEVENT"):
        try:
            start = _norm(comp.get("dtstart"))
            end = _norm(comp.get("dtend")) if comp.get("dtend") else None
            if end is None:
                dur = comp.get("duration")
                end = start + dur.dt if dur else start.replace(hour=23, minute=59)
            if end <= start:
                continue
            out.append({"uid": str(comp.get("uid") or ""), "title": str(comp.get("summary") or "Untitled"), "description": str(comp.get("description") or ""),
                        "location": str(comp.get("location") or ""), "start": start, "end": end})
        except Exception:
            continue
    return out
