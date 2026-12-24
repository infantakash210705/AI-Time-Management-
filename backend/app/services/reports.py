"""Reporting & analytics: time usage, productivity trends, task completion, CSV / PDF export."""
from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Project, Task, TimeEntry, User, utcnow
from . import categorizer
from .timeutil import to_local, tz_of


def _entries(db: Session, user_ids: list[int], start: datetime, end: datetime) -> list[TimeEntry]:
    return db.scalars(select(TimeEntry).where(TimeEntry.user_id.in_(user_ids), TimeEntry.end.is_not(None), TimeEntry.start >= start, TimeEntry.start < end).order_by(TimeEntry.start)).all()


def time_usage(db: Session, user_ids: list[int], start: datetime, end: datetime) -> dict:
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))}
    projects = {p.id: p.name for p in db.scalars(select(Project))}
    by_proj, by_cat, by_day, by_user = defaultdict(float), defaultdict(float), defaultdict(lambda: [0.0, 0.0]), defaultdict(float)
    total = prod = 0.0
    for e in _entries(db, user_ids, start, end):
        h = e.duration_seconds / 3600
        total += h
        productive = categorizer.is_productive(e.category) and e.category != "Break"
        prod += h if productive else 0
        by_proj[projects.get(e.project_id, "No project")] += h
        by_cat[e.category] += h
        day = to_local(e.start, tz_of(users[e.user_id])).date().isoformat()
        by_day[day][0 if productive else 1] += h
        by_user[users[e.user_id].full_name] += h
    r = lambda d: [{"name": k, "hours": round(v, 2)} for k, v in sorted(d.items(), key=lambda kv: -kv[1])]
    return {"total_hours": round(total, 2), "productive_hours": round(prod, 2), "non_productive_hours": round(total - prod, 2),
            "productive_ratio": round(prod / total, 3) if total else 0.0, "by_project": r(by_proj), "by_category": r(by_cat), "by_user": r(by_user),
            "by_day": [{"date": d, "productive": round(v[0], 2), "other": round(v[1], 2)} for d, v in sorted(by_day.items())]}


def productivity_trend(db: Session, user_ids: list[int], start: datetime, end: datetime) -> list[dict]:
    usage = time_usage(db, user_ids, start, end)["by_day"]
    out, window = [], []
    for row in usage:
        tot = row["productive"] + row["other"]
        window.append((row["productive"], tot))
        w = window[-7:]
        sp, st = sum(a for a, _ in w), sum(b for _, b in w)
        out.append({"date": row["date"], "hours": round(tot, 2), "productive_ratio": round(row["productive"] / tot, 3) if tot else 0, "ratio_7d": round(sp / st, 3) if st else 0})
    return out


def task_completion(db: Session, user_ids: list[int], start: datetime, end: datetime) -> dict:
    now = utcnow()
    tasks = db.scalars(select(Task).where(Task.assignee_id.in_(user_ids))).all()
    created = [t for t in tasks if start <= t.created_at < end]
    done = [t for t in tasks if t.completed_at and start <= t.completed_at < end]
    with_due = [t for t in done if t.due_at]
    on_time = [t for t in with_due if t.completed_at <= t.due_at]
    open_t = [t for t in tasks if t.status != "done"]
    overdue = [t for t in open_t if t.due_at and t.due_at < now]
    cycle = [(t.completed_at - t.created_at).total_seconds() / 86400 for t in done]
    weeks: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for t in created:
        weeks[t.created_at.strftime("%G-W%V")][0] += 1
    for t in done:
        weeks[t.completed_at.strftime("%G-W%V")][1] += 1
    return {"created": len(created), "completed": len(done), "completion_rate": round(len(done) / len(created), 3) if created else 0.0,
            "on_time_rate": round(len(on_time) / len(with_due), 3) if with_due else None, "open": len(open_t), "overdue": len(overdue),
            "avg_cycle_days": round(sum(cycle) / len(cycle), 1) if cycle else None, "by_week": [{"week": w, "created": v[0], "completed": v[1]} for w, v in sorted(weeks.items())]}


def full_report(db: Session, user_ids: list[int], start: datetime, end: datetime) -> dict:
    return {"range": {"start": start.isoformat() + "Z", "end": end.isoformat() + "Z"}, "time_usage": time_usage(db, user_ids, start, end),
            "productivity_trend": productivity_trend(db, user_ids, start, end), "tasks": task_completion(db, user_ids, start, end)}


def to_csv(db: Session, user_ids: list[int], start: datetime, end: datetime) -> str:
    users = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(user_ids)))}
    tasks = {t.id: t.title for t in db.scalars(select(Task).where(Task.assignee_id.in_(user_ids)))}
    projects = {p.id: p.name for p in db.scalars(select(Project))}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["user", "start_utc", "end_utc", "minutes", "project", "task", "category", "productive", "source", "focus_rating", "description"])
    for e in _entries(db, user_ids, start, end):
        safe = lambda s: ("'" + s) if s and s[0] in "=+-@" else s  # CSV-injection guard
        w.writerow([users.get(e.user_id, ""), e.start.isoformat(), e.end.isoformat(), round(e.duration_seconds / 60, 1), projects.get(e.project_id, ""), safe(tasks.get(e.task_id, "")),
                    e.category, int(e.is_productive), e.source, e.focus_rating or "", safe(e.description)])
    return buf.getvalue()


def to_pdf(report: dict, title: str, subtitle: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm, title=title)
    st = getSampleStyleSheet()
    tu, tk = report["time_usage"], report["tasks"]
    story = [Paragraph(title, st["Title"]), Paragraph(subtitle, st["Normal"]), Spacer(1, 12)]

    def table(rows, widths=None):
        t = Table(rows, colWidths=widths, hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B5D5B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                               ("FONTSIZE", (0, 0), (-1, -1), 9), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF3F3")])]))
        return t

    story += [Paragraph("Summary", st["Heading2"]), table([["Metric", "Value"], ["Total tracked hours", tu["total_hours"]], ["Productive hours", tu["productive_hours"]],
                                                          ["Non-productive hours", tu["non_productive_hours"]], ["Productive ratio", f"{round(tu['productive_ratio'] * 100)}%"],
                                                          ["Tasks created / completed", f"{tk['created']} / {tk['completed']}"], ["On-time completion", "n/a" if tk["on_time_rate"] is None else f"{round(tk['on_time_rate'] * 100)}%"],
                                                          ["Open / overdue tasks", f"{tk['open']} / {tk['overdue']}"]], [8 * cm, 6 * cm]), Spacer(1, 12)]
    for head, key in (("Time by project", "by_project"), ("Time by category", "by_category"), ("Time by person", "by_user")):
        if tu[key]:
            story += [Paragraph(head, st["Heading2"]), table([["Name", "Hours"]] + [[r["name"], r["hours"]] for r in tu[key][:15]], [10 * cm, 4 * cm]), Spacer(1, 10)]
    if report["productivity_trend"]:
        rows = [["Date", "Hours", "Productive", "7-day"]] + [[r["date"], r["hours"], f"{round(r['productive_ratio'] * 100)}%", f"{round(r['ratio_7d'] * 100)}%"] for r in report["productivity_trend"][-14:]]
        story += [Paragraph("Productivity trend (last 14 days)", st["Heading2"]), table(rows, [4 * cm, 3 * cm, 3 * cm, 3 * cm])]
    doc.build(story)
    return buf.getvalue()
