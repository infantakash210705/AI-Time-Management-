"""Natural-language understanding for tasks and commands.

* Rule-based extraction of due date/time, priority, duration, project and assignee from free text
  ("Finish the quarterly report by Friday 5pm, high priority, 2 hours").
* spaCy (open source) is used when installed: tokenisation + named-entity recognition (PERSON) for assignee hints.
  Everything degrades gracefully to the regex engine when spaCy or its model is unavailable.
* The scikit-learn categoriser tags the category.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import categorizer

try:  # optional dependency
    import spacy
    try:
        _nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
    except Exception:
        _nlp = spacy.blank("en")
except Exception:  # pragma: no cover
    _nlp = None

WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
            "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MON = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
_WD = "monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues|tue|wed|thurs|thur|thu|fri|sat|sun"

PRIORITY_RULES = [
    (4, r"\b(urgent(?:ly)?|asap|critical|immediately|emergency|top priority|p1)\b"),
    (3, r"\b(high[\s-]priority|priority high|important|high prio|p2)\b"),
    (1, r"\b(low[\s-]priority|no rush|whenever|someday|p4|low prio)\b"),
    (2, r"\b(medium[\s-]priority|normal priority|p3)\b"),
]
LEAD_IN = r"^(?:please\s+)?(?:(?:add|create|new|make)\s+(?:a\s+)?(?:new\s+)?(?:task|todo|to-do|reminder)(?:\s+(?:to|for|called|named))?|remind\s+me\s+to|i\s+(?:need|have|want)\s+to|add|todo|task)\s*[:\-]?\s*"


def _span_remove(text: str, spans: list[tuple[int, int]]) -> str:
    out, last = [], 0
    for s, e in sorted(spans):
        if s < last:
            continue
        out.append(text[last:s])
        last = e
    out.append(text[last:])
    return "".join(out)


def _parse_time(low: str, spans: list):
    """Return (hour, minute) or None; records spans."""
    m = re.search(r"\b(?:at\s+|by\s+|before\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
    if m:
        h, mi = int(m.group(1)) % 12, int(m.group(2) or 0)
        if m.group(3) == "pm":
            h += 12
        spans.append(m.span())
        return h, mi
    m = re.search(r"\b(?:at\s+|by\s+|before\s+)?([01]?\d|2[0-3]):([0-5]\d)\b", low)
    if m:
        spans.append(m.span())
        return int(m.group(1)), int(m.group(2))
    for pat, hm in ((r"\b(?:eod|end of (?:the )?day|cob)\b", (17, 0)), (r"\bnoon\b", (12, 0)), (r"\bmidnight\b", (23, 59)),
                    (r"\b(?:this\s+|in the\s+)?morning\b", (9, 0)), (r"\b(?:this\s+|in the\s+)?afternoon\b", (15, 0)),
                    (r"\b(?:this\s+|in the\s+)?evening\b", (18, 0)), (r"\btonight\b", (21, 0))):
        m = re.search(pat, low)
        if m:
            spans.append(m.span())
            return hm
    return None


def parse_due(text: str, now_utc: datetime, tz: ZoneInfo) -> tuple[datetime | None, list[tuple[int, int]]]:
    """Parse the due date/time expression. Returns (naive UTC datetime | None, spans to strip from the title)."""
    low = text.lower()
    spans: list[tuple[int, int]] = []
    now_local = now_utc.replace(tzinfo=timezone.utc).astimezone(tz)
    today = now_local.date()
    date = None

    m = re.search(r"\bin\s+(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?|days?|weeks?)\b", low)
    if m:  # relative offset -> absolute moment, no further date logic
        n, unit = float(m.group(1)), m.group(2)
        delta = timedelta(minutes=n) if unit.startswith("min") else timedelta(hours=n) if unit.startswith(("hour", "hr")) else \
            timedelta(days=n) if unit.startswith("day") else timedelta(weeks=n)
        spans.append(m.span())
        due_local = now_local + delta
        if unit.startswith(("day", "week")):
            t = _parse_time(low, spans)
            due_local = due_local.replace(hour=(t or (17, 0))[0], minute=(t or (17, 0))[1], second=0, microsecond=0)
        return due_local.astimezone(timezone.utc).replace(tzinfo=None, second=0, microsecond=0), spans

    if (m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", low)):
        try:
            date = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date()
            spans.append(m.span())
        except ValueError:
            pass
    if date is None and (m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})[a-z]*\b(?:,?\s+(\d{{4}}))?", low)):
        day, mon, yr = int(m.group(1)), MONTHS[m.group(2)], int(m.group(3) or today.year)
        spans.append(m.span())
    elif date is None and (m := re.search(rf"\b({_MON})[a-z]*\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", low)):
        day, mon, yr = int(m.group(2)), MONTHS[m.group(1)], int(m.group(3) or today.year)
        spans.append(m.span())
    else:
        day = mon = yr = None
    if date is None and day:
        try:
            date = datetime(yr, mon, day).date()
            if not (m and m.group(3)) and date < today:
                date = datetime(yr + 1, mon, day).date()
        except ValueError:
            date = None

    if date is None:
        rules = [
            (r"\bday after tomorrow\b", lambda: today + timedelta(days=2)),
            (r"\btomorrow\b", lambda: today + timedelta(days=1)),
            (r"\btoday\b|\btonight\b", lambda: today),
            (r"\b(?:end of (?:the )?week|eow)\b", lambda: today + timedelta(days=(4 - today.weekday()) % 7)),
            (r"\bnext week\b", lambda: today + timedelta(days=7 - today.weekday())),
            (r"\b(?:end of (?:the )?month|eom)\b", lambda: (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)),
        ]
        for pat, fn in rules:
            if (m := re.search(pat, low)):
                date = fn()
                spans.append(m.span())
                break
    if date is None and (m := re.search(rf"\bnext\s+({_WD})\b", low)):
        date = today + timedelta(days=7 - today.weekday()) + timedelta(days=WEEKDAYS[m.group(1)])
        spans.append(m.span())
    if date is None and (m := re.search(rf"\b(?:this\s+|on\s+|by\s+|before\s+|until\s+)?({_WD})\b", low)):
        date = today + timedelta(days=(WEEKDAYS[m.group(1)] - today.weekday()) % 7)
        spans.append(m.span())

    t = _parse_time(low, spans)
    if date is None and t is None:
        return None, []
    if date is None:  # only a time given -> today, or tomorrow if already passed
        date = today
        if datetime.combine(date, datetime.min.time()).replace(hour=t[0], minute=t[1]) <= now_local.replace(tzinfo=None):
            date = today + timedelta(days=1)
    h, mi = t or (17, 0)
    due_local = datetime(date.year, date.month, date.day, h, mi, tzinfo=tz)
    return due_local.astimezone(timezone.utc).replace(tzinfo=None), spans


def parse_duration(text: str) -> tuple[int | None, list[tuple[int, int]]]:
    low = text.lower()
    m = re.search(r"\b(\d+)\s*h(?:ours?|rs?)?\s*(?:and\s*)?(\d+)\s*m(?:in(?:ute)?s?)?\b", low)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)), [m.span()]
    m = re.search(r"\b(?:for\s+|takes?\s+|~\s*)?(\d+(?:\.\d+)?)\s*(hours?|hrs?|hr|h)\b", low)
    if m:
        return int(float(m.group(1)) * 60), [m.span()]
    m = re.search(r"\b(?:for\s+|takes?\s+)?(\d+)\s*(minutes?|mins?|min)\b", low)
    if m:
        return int(m.group(1)), [m.span()]
    if (m := re.search(r"\bhalf an hour\b", low)):
        return 30, [m.span()]
    if (m := re.search(r"\ban hour\b", low)):
        return 60, [m.span()]
    return None, []


def parse_priority(text: str) -> tuple[int | None, list[tuple[int, int]]]:
    low = text.lower()
    for level, pat in PRIORITY_RULES:
        if (m := re.search(pat, low)):
            return level, [m.span()]
    return None, []


def _clean_title(t: str) -> str:
    t = re.sub(r"\b(?:with\s+)?(?:priority|prio)\b", " ", t, flags=re.I)
    t = re.sub(r"\b(?:by|before|due|on|until|at|for|in|within|takes?|about|around)\b\s*(?=[,.;:]|$)", " ", t.strip(), flags=re.I)
    t = re.sub(r"(?:\s+(?:by|before|due|on|until|at|for|in|within|takes?|about|around|with|and))+\s*$", "", t.strip(), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,.;:-")
    return (t[:1].upper() + t[1:]) if t else t


def person_entities(text: str) -> list[str]:
    if _nlp is None or not _nlp.has_pipe("ner"):
        return []
    return [e.text for e in _nlp(text).ents if e.label_ == "PERSON"]


def parse_task(text: str, now_utc: datetime, tz: ZoneInfo | None = None, projects: list[dict] | None = None,
               users: list[dict] | None = None) -> dict:
    """Turn a sentence into structured task fields."""
    tz = tz or ZoneInfo("UTC")
    raw = text.strip()
    body = re.sub(LEAD_IN, "", raw, flags=re.I)
    spans: list[tuple[int, int]] = []

    prio, ps = parse_priority(body)
    spans += ps
    dur, ds = parse_duration(body)
    # a duration like "2 hours" must not swallow an "in 2 hours" due offset
    due, dspans = parse_due(body, now_utc, tz)
    if dur is not None and re.search(r"\bin\s+" + re.escape(body[ds[0][0]:ds[0][1]].replace("for ", "").strip()), body.lower()):
        dur, ds = None, []
    spans += ds + dspans

    project_id = project_name = None
    for p in projects or []:
        pat = re.compile(rf"\b(?:(?:in|for|on)\s+(?:the\s+)?(?:project\s+)?)?{re.escape(p['name'].lower())}(?:\s+project)?\b", re.I)
        if (m := pat.search(body)):
            project_id, project_name = p["id"], p["name"]
            spans.append(m.span())
            break

    assignee_id = assignee_name = None
    for u in users or []:
        first = u["full_name"].split()[0].lower()
        pat = re.compile(rf"\b(?:assign(?:ed)?\s+(?:it\s+)?to|for|ask|tell)\s+{re.escape(first)}\b", re.I)
        if (m := pat.search(body)):
            assignee_id, assignee_name = u["id"], u["full_name"]
            spans.append(m.span())
            break
    people = person_entities(body)

    title = _clean_title(_span_remove(body, spans)) or raw[:120]
    category, conf, _ = categorizer.classify(title)
    found = sum(x is not None for x in (prio, dur, due, project_id))
    return {
        "title": title, "due_at": due, "priority": prio or 2, "priority_detected": prio is not None,
        "estimate_minutes": dur or 60, "duration_detected": dur is not None, "category": category,
        "category_confidence": round(conf, 2), "project_id": project_id, "project_name": project_name,
        "assignee_id": assignee_id, "assignee_name": assignee_name, "people": people,
        "extracted_fields": found, "engine": "spacy+rules" if (_nlp is not None) else "rules",
    }
