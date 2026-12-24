"""Validate the AI/ML components on the demo personas and write docs/ML_VALIDATION.md.

Run:  cd backend && python scripts/validate_models.py
Everything here is measured on the seeded demo data (synthetic but pattern-realistic) - it demonstrates the pipeline works;
accuracy on real users must be re-measured once real data exists.
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/v.db", TESTING="1", SEED_DEMO="0", MODEL_DIR=f"{tmp}/m")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from sklearn.metrics import r2_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import CalendarEvent, Task, User
from app.services import anomaly, categorizer, productivity, scheduling
from app.services.seed import seed_demo
from app.services.timeutil import to_local, tz_of, work_windows

Base.metadata.create_all(engine)
db = SessionLocal()
seed_demo(db, days=56, tz="UTC")
lines = ["# AI / ML validation report", "", f"Generated {datetime.now(timezone.utc).replace(tzinfo=None):%Y-%m-%d %H:%M} UTC by `backend/scripts/validate_models.py` on the seeded demo data (4 personas, 56 days).",
         "The demo data is synthetic but follows realistic patterns; these numbers prove the pipeline works end to end, not real-world accuracy.", ""]

# ---- 1. activity categoriser ----
texts, labels = [], []
for c, items in categorizer.SEED.items():
    texts += items
    labels += [c] * len(items)
cv = cross_val_score(categorizer._build(), texts, labels, cv=StratifiedKFold(5, shuffle=True, random_state=0), scoring="accuracy")
held = [("PyCharm - fix_orders.py", "Development"), ("Slack - #engineering general chat", "Communication"), ("Figma - checkout screens v3", "Design"), ("Zoom Meeting - sprint review", "Meetings"),
        ("Netflix - Season 2 Episode 4", "Entertainment"), ("Instagram - Explore", "Social Media"), ("Jupyter Notebook - churn_model.ipynb", "Data & Analytics"), ("Confluence - onboarding guide", "Documentation"),
        ("Coursera - Deep Learning Week 3", "Learning"), ("Jira - Sprint 24 board", "Planning"), ("Stack Overflow - python asyncio error", "Research"), ("Gmail - Inbox (12)", "Communication"),
        ("YouTube Music - lofi mix", "Entertainment"), ("Visual Studio Code - routes.py", "Development"), ("Excel - budget_q3.xlsx", "Data & Analytics"), ("Twitter / X - Home", "Social Media"),
        ("HR portal - leave application", "Admin"), ("Teams - Weekly sync call", "Meetings"), ("GitHub - Pull request #482", "Development"), ("Reddit - r/programming", "Social Media"),
        ("fixing the failing checkout test", "Development"), ("drafting the migration plan document", "Documentation"), ("call with the client about requirements", "Meetings"),
        ("reconciling this month's expense claims", "Admin"), ("sorting backlog and priorities for next sprint", "Planning"), ("reading about vector databases", "Research"),
        ("revising operating systems for the exam", "Learning"), ("visualising sales numbers with pivot tables", "Data & Analytics"), ("answering emails from vendors", "Communication"),
        ("designing the onboarding screens", "Design"), ("watching funny shorts", "Entertainment"), ("scrolling through feed", "Social Media"), ("coffee break", "Break"),
        ("implement caching for the search endpoint", "Development"), ("update the user guide", "Documentation"), ("team retrospective", "Meetings"), ("benchmarking two libraries", "Research"),
        ("online course on kubernetes basics", "Learning"), ("building a churn dashboard", "Data & Analytics"), ("create logo variations", "Design")]
model = categorizer.train()
pred = lambda t: categorizer.classify(t, min_conf=0.0)[0]
hits = sum(pred(t) == y for t, y in held)
ml_only = sum(model.predict([t])[0] == y for t, y in held)
lines += ["## 1. Activity categoriser (TF-IDF + logistic regression)", "", f"* ML model only, 5-fold cross-validated accuracy on {len(texts)} distinct hand-written phrases (13 classes, ~{len(texts) // 13} per class): **{cv.mean():.1%}** (+/- {cv.std():.1%}) - small training set, so it keeps improving as users correct entries",
          f"* Hold-out set of {len(held)} unseen window titles / task phrases - ML model alone: **{ml_only}/{len(held)} ({ml_only / len(held):.0%})**",
          f"* Same hold-out with the shipped hybrid (known-app keyword layer + ML): **{hits}/{len(held)} ({hits / len(held):.0%})**",
          "* Caveat: the hold-out phrases were written by the developer, not collected from independent users, so the hold-out figures are optimistic. Treat the cross-validated number as the conservative estimate and re-measure on real corrected entries (Admin > Retrain models).", ""]
for t, y in held:
    p = pred(t)
    if p != y:
        lines.append(f"  * miss: '{t}' expected {y}, got {p}")
lines.append("")

# ---- 2. productivity model vs prior-only baseline ----
lines += ["## 2. Productivity prediction (GradientBoosting vs circadian prior)", "", "| Persona | Samples | R2 model (hold-out) | R2 prior only | Detected best window | True generating peak |", "|---|---|---|---|---|---|"]
for e, name in (("arjun", "Arjun"), ("priya", "Priya"), ("karthik", "Karthik")):
    u = db.scalar(select(User).where(User.email == f"{e}@timeai.dev"))
    ctx = productivity.get_context(db, u)
    X, y, w, _ = productivity.build_samples(db, u)
    rng = np.random.RandomState(0)
    idx = rng.permutation(len(y)); cut = int(len(y) * 0.8); te = idx[cut:]
    base = [productivity.prior(x[7], u.focus_period) for x in X[te]]
    r2_prior = r2_score(y[te], base, sample_weight=w[te])
    win = productivity.windows(db, u)
    best = win["high"][0] if win["high"] else {"start": "-", "end": "-"}
    lines.append(f"| {name} | {ctx.n_samples} | {ctx.r2:.2f} | {r2_prior:.2f} | {best['start']}-{best['end']} | 09:00-12:00 (late-morning peak in seed) |")
lines.append("")

# ---- 3. anomaly detection ----
lines += ["## 3. Anomaly detection on personas with known ground truth", "", "| Persona | Ground truth | Status | Burnout risk | Procrastination risk | Correct |", "|---|---|---|---|---|---|"]
truth = {"arjun": ("healthy", "healthy"), "priya": ("burnout", "at_risk"), "karthik": ("procrastination", "at_risk"), "divya": ("healthy (little data)", "healthy")}
ok = 0
for e, (gt, exp) in truth.items():
    u = db.scalar(select(User).where(User.email == f"{e}@timeai.dev"))
    s = anomaly.scan(db, u)
    good = s["status"] == exp and (e != "priya" or s["burnout_risk"] > s["procrastination_risk"]) and (e != "karthik" or s["procrastination_risk"] > s["burnout_risk"])
    ok += good
    lines.append(f"| {u.full_name} | {gt} | {s['status']} | {s['burnout_risk']} | {s['procrastination_risk']} | {'yes' if good else 'NO'} |")
lines += ["", f"**{ok}/{len(truth)} personas classified correctly** (type of problem and severity).", ""]

# ---- 4. scheduler vs naive baseline ----
lines += ["## 4. Scheduler vs naive 'earliest free slot' baseline", "", "Same tasks, same meetings, same working hours. Productivity = model-predicted focus level of the hours used (higher is better).", "",
          "| Persona | AI productivity | Naive productivity | Gain | Conflicts | Deadline violations | Runtime |", "|---|---|---|---|---|---|---|"]
for e in ("arjun", "priya", "karthik"):
    u = db.scalar(select(User).where(User.email == f"{e}@timeai.dev"))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    t0 = time.time()
    r = scheduling.auto_schedule(db, u, 7, now=now)
    dt = time.time() - t0
    blocks = db.scalars(select(CalendarEvent).where(CalendarEvent.owner_id == u.id, CalendarEvent.kind == "task_block")).all()
    tasks = {t.id: t for t in db.scalars(select(Task).where(Task.assignee_id == u.id))}
    viol = sum(1 for b in blocks if tasks[b.task_id].due_at and tasks[b.task_id].due_at > now and b.end > tasks[b.task_id].due_at)  # tasks already overdue are scheduled ASAP and excluded
    ctx = productivity.get_context(db, u)
    tz = tz_of(u)
    mins = sum((b.end - b.start).total_seconds() / 60 for b in blocks)
    # naive baseline: fill earliest free time in due-date order with the same amount of minutes
    busy = scheduling.busy_intervals(db, u.id, now, now + timedelta(days=7))
    from app.services.timeutil import subtract
    free = subtract(work_windows(u, now, now + timedelta(days=7)), [(b.start, b.end) for b in blocks if False] + busy)
    need, scores = mins, []
    for s_, e_ in free:
        cur = s_
        while cur < e_ and need > 0:
            step = min(30, (e_ - cur).total_seconds() / 60, need)
            loc = to_local(cur, tz)
            scores.append((ctx.score(loc.hour + 0.5, loc.weekday(), ""), step))
            cur += timedelta(minutes=step); need -= step
    naive = sum(a * b for a, b in scores) / max(1, sum(b for _, b in scores))
    ai = r["avg_predicted_productivity"]
    lines.append(f"| {u.full_name} | {ai:.2f} | {naive:.2f} | {(ai / naive - 1):+.0%} | {r['conflicts']} | {viol} | {dt:.2f} s |")
lines += ["", "Gain is small or negative for people who are already overloaded (Priya): there is simply no spare peak time, and light tasks are deliberately placed in low-energy hours. Impossible deadlines are reported as at-risk instead of being overbooked (see `test_scheduler_flags_impossible_deadlines_instead_of_overbooking`).", ""]
out = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs", "ML_VALIDATION.md")
open(out, "w").write("\n".join(lines))
print("\n".join(lines))
