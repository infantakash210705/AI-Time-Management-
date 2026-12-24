"""Personalised recommendations: behaviour -> concrete advice + named strategy + free/open-source tools."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CalendarEvent, Task, TimeEntry, User, utcnow
from . import allocation, anomaly, metrics, productivity

STRATEGIES = {
    "pomodoro": {"name": "Pomodoro technique", "how": "Work in 25-minute sprints with a 5-minute break; take a longer break after four. The Time tracker page has a built-in Pomodoro timer."},
    "time_blocking": {"name": "Time blocking", "how": "Give every important task a calendar block. Use 'Auto-plan my week' so blocks land in your best hours."},
    "eisenhower": {"name": "Eisenhower matrix", "how": "Sort work by urgent/important. Do important+urgent now, schedule important, delegate or drop the rest."},
    "eat_the_frog": {"name": "Eat the frog", "how": "Start the day with the hardest, most valuable task while energy is highest."},
    "two_minute": {"name": "Two-minute rule", "how": "If a task takes under two minutes, do it immediately instead of tracking it."},
    "batching": {"name": "Task batching", "how": "Group emails, messages and admin into one or two fixed slots a day to avoid context switching."},
    "deep_work": {"name": "Deep-work blocks", "how": "Protect 90-120 minutes of notification-free focus on your peak window."},
    "timeboxing": {"name": "Timeboxing", "how": "Decide in advance how long a task deserves and stop when the box ends."},
    "weekly_review": {"name": "Weekly review", "how": "Spend 20 minutes each Friday reviewing finished work, re-estimating and re-prioritising."},
    "digital_detox": {"name": "Distraction blocking", "how": "Block distracting sites during focus blocks and check them in scheduled breaks."},
}
TOOLS = {
    "tracking": ["ActivityWatch (open-source automatic time tracker)", "This app's tracker agent (tracker-agent/agent.py)"],
    "blocking": ["LeechBlock NG (free browser extension)", "Cold Turkey Blocker (free tier)"],
    "tasks": ["Vikunja (open-source to-do)", "Super Productivity (open-source)"],
    "notes": ["Logseq (open source)", "Obsidian (free for personal use)"],
    "calendar": ["Cal.com (open-source scheduling)", "Thunderbird calendar (open source)"],
    "focus": ["Pomodoro timer built into this app", "Tomato Timer (free web app)"],
}


def _rec(priority: int, title: str, why: str, action: str, strategy: str, tools: str | None = None, kind: str = "improve") -> dict:
    return {"priority": priority, "kind": kind, "title": title, "why": why, "action": action, "strategy": STRATEGIES[strategy], "tools": TOOLS.get(tools, []) if tools else []}


def build(db: Session, user: User) -> list[dict]:
    now = utcnow()
    k = metrics.kpis(db, user, 7)
    win = productivity.windows(db, user)
    scan = anomaly.scan(db, user)
    alloc = allocation.recommend(db, user)
    recs: list[dict] = []
    alert_types = {a["type"] for a in scan["alerts"]}

    if "burnout" in alert_types or scan["burnout_risk"] >= 50:
        recs.append(_rec(1, "Protect your recovery time", f"Burnout risk is {scan['burnout_risk']}/100: long days, late-night or weekend work show up in your history.",
                         f"Cap work at {user.daily_hours_target:g} h/day, end by {user.work_end}, and move one low-priority task to next week.", "timeboxing", "calendar"))
    if "procrastination" in alert_types or scan["procrastination_risk"] >= 50:
        recs.append(_rec(1, "Break the procrastination loop", "Tasks near deadlines are untouched and/or distraction time is high.",
                         "Start the smallest next step of your most overdue task for 25 minutes right now.", "pomodoro", "blocking"))
    if k["tracked_hours"] > 0 and k["productive_ratio"] < 0.7:
        recs.append(_rec(2, "Cut distraction time", f"Only {round(k['productive_ratio'] * 100)}% of tracked time this week was productive ({k['distraction_hours']} h on distractions).",
                         "Block distracting sites during your focus windows and check them only in breaks.", "digital_detox", "blocking"))
    if win["high"]:
        w = win["high"][0]
        recs.append(_rec(2, f"Use your peak window ({w['start']}-{w['end']})", f"Predicted productivity is highest then ({round(w['score'] * 100)}%).",
                         "Schedule your hardest task in this window and keep meetings out of it.", "eat_the_frog", "focus", kind="strength"))
    if win["low"]:
        w = win["low"][0]
        recs.append(_rec(3, f"Batch light work at {w['start']}-{w['end']}", f"Your energy is typically lowest then ({round(w['score'] * 100)}%).",
                         "Do email, admin and quick tasks here instead of deep work.", "batching", "tasks"))
    if alloc["at_risk"] and alloc["utilisation"] <= 1.0:
        recs.append(_rec(1, "Deadlines cannot all be met", f"{len(alloc['at_risk'])} task(s) do not fit into the time you have before they are due.",
                         "Ask to move the least critical deadline(s) or hand one task over - see the allocation table.", "eisenhower", "tasks"))
    if alloc["utilisation"] > 1.0:
        recs.append(_rec(1, "You are over capacity this week", f"Planned work is {round(alloc['utilisation'] * 100)}% of the time you actually have.",
                         "Defer or delegate the lowest-urgency tasks listed in the Insights allocation table.", "eisenhower", "tasks"))
    r = alloc["estimate_ratios"]
    if r["samples"] >= 3 and r["overall"] > 1.2:
        recs.append(_rec(2, "Pad your estimates", f"Tasks take {r['overall']}x your estimates on average.", f"Multiply estimates by about {r['overall']} - the scheduler already does this for you.", "timeboxing"))
    elif r["samples"] >= 3 and r["overall"] < 0.8:
        recs.append(_rec(3, "Your estimates are generous", f"Tasks take only {r['overall']}x the estimate.", "Tighten estimates to create room for new work.", "timeboxing", kind="strength"))
    horizon = now + timedelta(days=7)
    meet_min = sum((e.end - e.start).total_seconds() / 60 for e in db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == user.id, CalendarEvent.kind.in_(["meeting", "external"]), CalendarEvent.start >= now, CalendarEvent.start < horizon)))
    if alloc["capacity_minutes"] and meet_min / max(1, alloc["capacity_minutes"] + meet_min) > 0.35:
        recs.append(_rec(2, "Meetings dominate your week", f"{round(meet_min / 60, 1)} h of meetings are booked in the next 7 days.", "Cluster meetings on one or two days and keep the rest for focus.", "deep_work", "calendar"))
    sw = db.scalars(select(TimeEntry).where(TimeEntry.user_id == user.id, TimeEntry.start >= now - timedelta(days=7), TimeEntry.end.is_not(None))).all()
    if len(sw) > 7 * 12:
        recs.append(_rec(3, "Too much context switching", f"{len(sw)} separate time entries in a week.", "Group similar work into longer blocks.", "batching", "focus"))
    open_n = db.scalar(select(func.count(Task.id)).where(Task.assignee_id == user.id, Task.status != "done")) or 0
    if open_n > 20:
        recs.append(_rec(3, "Trim your backlog", f"{open_n} open tasks is a lot to keep in your head.", "Archive anything older than a month that you will not do.", "weekly_review", "tasks"))
    if k["tracked_hours"] == 0:
        recs.append(_rec(2, "Start tracking time", "There is no tracked time this week, so predictions are based on a generic daily rhythm.", "Start the timer on your next task or run the automatic tracker agent.", "time_blocking", "tracking"))
    if not recs:
        recs.append(_rec(3, "You are on track", "No warning signs found in your recent patterns.", "Keep your current rhythm and do a quick weekly review.", "weekly_review", None, kind="strength"))
    return sorted(recs, key=lambda r: r["priority"])[:8]


def weekly_review(db: Session, user: User) -> dict:
    this, prev = metrics.kpis(db, user, 7), None
    ms = metrics.recent(db, user, 14)
    pw = ms[:7]
    ptr = sum(m.tracked_minutes for m in pw)
    prev = {"tracked_hours": round(ptr / 60, 1), "productive_ratio": round(sum(m.productive_minutes for m in pw) / ptr, 3) if ptr else 0}
    best = max(ms[-7:], key=lambda m: m.productive_minutes, default=None)
    scan = anomaly.scan(db, user)
    delta = this["tracked_hours"] - prev["tracked_hours"]
    lines = [f"You tracked {this['tracked_hours']} h this week ({'+' if delta >= 0 else ''}{round(delta, 1)} h vs last week) with {round(this['productive_ratio'] * 100)}% productive time.",
             f"You completed {this['tasks_completed']} task(s)." + (f" Your most productive day was {best.day.strftime('%A')} ({round(best.productive_minutes / 60, 1)} h productive)." if best and best.productive_minutes else "")]
    if this["avg_focus"]:
        lines.append(f"Average self-rated focus: {this['avg_focus']}/5.")
    lines.append({"healthy": "No unusual patterns detected - keep it up.", "watch": "A few mild signals are worth watching (see alerts).", "at_risk": "Some warning signs need attention (see alerts and recommendations)."}[scan["status"]])
    return {"summary": " ".join(lines), "this_week": this, "last_week": prev, "status": scan["status"], "alerts": scan["alerts"][:4]}
