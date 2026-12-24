"""Productivity prediction (scikit-learn GradientBoostingRegressor) + high/low productivity windows.

Training data: the user's own tracked time, bucketed per (day, hour, category); the target is a 0..1
productivity score built from self-rated focus (1-5) where available, otherwise productive/non-productive tagging.
With little history the model is blended with a circadian prior (weight grows with the amount of data),
so predictions are sensible from day one and become personal over time.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import r2_score
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import TimeEntry, User, utcnow
from . import categorizer
from .timeutil import to_local, tz_of, work_days_of

CATS = categorizer.CATEGORIES
MIN_SAMPLES_FOR_MODEL = 40


def prior(hour: float, focus_period: str = "auto") -> float:
    """Circadian prior: late-morning peak, post-lunch dip, smaller afternoon peak (0..1)."""
    g = lambda mu, sd: math.exp(-((hour - mu) ** 2) / (2 * sd ** 2))
    if focus_period == "morning":
        v = 0.12 + 0.8 * g(10, 2.0) + 0.3 * g(15.5, 1.5)
    elif focus_period == "afternoon":
        v = 0.12 + 0.35 * g(10, 1.5) + 0.8 * g(15, 2.0)
    elif focus_period == "evening":
        v = 0.12 + 0.25 * g(10, 1.5) + 0.8 * g(19, 2.0)
    else:
        v = 0.12 + 0.7 * g(10.5, 1.8) + 0.4 * g(16, 1.6) - 0.1 * g(14, 1.0)
    return float(min(1.0, max(0.05, v)))


def _features(hour: float, dow: int, category: str) -> list[float]:
    ang, wk = 2 * math.pi * hour / 24, 2 * math.pi * dow / 7
    cat = [1.0 if category == c else 0.0 for c in CATS]
    return [math.sin(ang), math.cos(ang), math.sin(2 * ang), math.cos(2 * ang), math.sin(wk), math.cos(wk), 1.0 if dow >= 5 else 0.0, float(hour)] + cat


def _target(e: TimeEntry) -> float:
    if e.focus_rating:
        return (e.focus_rating - 1) / 4.0
    return 0.72 if e.is_productive else 0.12


@dataclass
class Context:
    user_id: int
    focus_period: str
    n_samples: int = 0
    model: GradientBoostingRegressor | None = None
    r2: float | None = None
    weight: float = 0.0
    category_weights: dict = field(default_factory=dict)
    signature: tuple = ()

    @property
    def model_type(self) -> str:
        return "gradient_boosting+prior" if self.model is not None else "circadian_prior"

    def score(self, hour: float, dow: int, category: str | None = None) -> float:
        base = prior(hour, self.focus_period)
        if self.model is None:
            return base
        cats = [category] if category else list(self.category_weights.keys()) or ["Development"]
        ws = [1.0] if category else [self.category_weights[c] for c in cats]
        X = np.array([_features(hour, dow, c) for c in cats])
        pred = float(np.average(np.clip(self.model.predict(X), 0, 1), weights=ws))
        return float(self.weight * pred + (1 - self.weight) * base)


_cache: dict[int, Context] = {}


def _signature(db: Session, user: User) -> tuple:
    n, last = db.execute(select(func.count(TimeEntry.id), func.max(TimeEntry.end)).where(TimeEntry.user_id == user.id, TimeEntry.end.is_not(None))).one()
    return (n, last, user.focus_period, user.timezone)


def build_samples(db: Session, user: User, days: int = 120):
    tz = tz_of(user)
    since = utcnow() - timedelta(days=days)
    entries = db.scalars(select(TimeEntry).where(TimeEntry.user_id == user.id, TimeEntry.end.is_not(None), TimeEntry.start >= since)).all()
    buckets: dict[tuple, list[tuple[float, float]]] = defaultdict(list)  # (date, hour, cat) -> [(minutes, target)]
    for e in entries:
        if e.duration_seconds < 300 or e.category == "Break":
            continue
        cur, end = e.start, e.end
        while cur < end:
            nxt = min(end, cur.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
            loc = to_local(cur, tz)
            buckets[(loc.date(), loc.hour, e.category)].append(((nxt - cur).total_seconds() / 60, _target(e)))
            cur = nxt
    X, y, wts = [], [], []
    cat_minutes: dict[str, float] = defaultdict(float)
    for (d, h, c), items in buckets.items():
        mins = sum(m for m, _ in items)
        if mins < 10:
            continue
        X.append(_features(h + 0.5, d.weekday(), c))
        y.append(sum(m * t for m, t in items) / mins)
        wts.append(mins)
        if categorizer.is_productive(c):
            cat_minutes[c] += mins
    return np.array(X), np.array(y), np.array(wts), cat_minutes


def get_context(db: Session, user: User) -> Context:
    sig = _signature(db, user)
    ctx = _cache.get(user.id)
    if ctx and ctx.signature == sig:
        return ctx
    ctx = Context(user_id=user.id, focus_period=user.focus_period, signature=sig)
    X, y, w, cat_minutes = build_samples(db, user)
    ctx.n_samples = len(y)
    tot = sum(cat_minutes.values()) or 1.0
    ctx.category_weights = {c: m / tot for c, m in cat_minutes.items()} if cat_minutes else {}
    if len(y) >= MIN_SAMPLES_FOR_MODEL:
        rng = np.random.RandomState(0)
        idx = rng.permutation(len(y))
        cut = int(len(y) * 0.8)
        tr, te = idx[:cut], idx[cut:]
        m = GradientBoostingRegressor(n_estimators=120, max_depth=3, learning_rate=0.08, subsample=0.85, random_state=0)
        m.fit(X[tr], y[tr], sample_weight=w[tr])
        if len(te) >= 8:
            ctx.r2 = float(r2_score(y[te], m.predict(X[te]), sample_weight=w[te]))
        m.fit(X, y, sample_weight=w)
        ctx.model = m
        ctx.weight = min(0.9, len(y) / 250 + 0.35)
    _cache[user.id] = ctx
    return ctx


def heatmap(db: Session, user: User, category: str | None = None) -> list[list[float]]:
    ctx = get_context(db, user)
    return [[round(ctx.score(h + 0.5, d, category), 3) for h in range(24)] for d in range(7)]


def _runs(hours: list[int]) -> list[tuple[int, int]]:
    runs, start, prev = [], None, None
    for h in hours:
        if start is None:
            start = prev = h
        elif h == prev + 1:
            prev = h
        else:
            runs.append((start, prev + 1))
            start = prev = h
    if start is not None:
        runs.append((start, prev + 1))
    return runs


def windows(db: Session, user: User) -> dict:
    """Average the heat-map over the user's working days; return peak (high) and trough (low) windows."""
    hm = np.array(heatmap(db, user))
    days = sorted(work_days_of(user)) or [0, 1, 2, 3, 4]
    avg = hm[days].mean(axis=0)
    ws, we = int(user.work_start.split(":")[0]), int(user.work_end.split(":")[0]) + (1 if user.work_end.split(":")[1] != "00" else 0)
    hours = [h for h in range(ws, min(24, we))] or list(range(9, 18))
    vals = np.array([avg[h] for h in hours])
    hi, lo = vals.mean() + 0.45 * vals.std(), vals.mean() - 0.45 * vals.std()
    high = [h for h, v in zip(hours, vals) if v >= hi]
    low = [h for h, v in zip(hours, vals) if v <= lo]
    fmt = lambda r: {"start": f"{r[0]:02d}:00", "end": f"{r[1]:02d}:00", "score": round(float(np.mean([avg[h] for h in range(r[0], r[1])])), 2)}
    return {"hourly_average": [round(float(x), 3) for x in avg], "high": [fmt(r) for r in _runs(high)], "low": [fmt(r) for r in _runs(low)],
            "work_hours": [ws, we]}


def forecast(db: Session, user: User, days: int = 7) -> list[dict]:
    ctx = get_context(db, user)
    tz = tz_of(user)
    ws, we = int(user.work_start[:2]), int(user.work_end[:2])
    start = to_local(utcnow(), tz).date()
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        if d.weekday() not in work_days_of(user):
            out.append({"date": d.isoformat(), "weekday": d.strftime("%a"), "expected": None, "working_day": False})
            continue
        vals = [ctx.score(h + 0.5, d.weekday()) for h in range(ws, max(ws + 1, we))]
        out.append({"date": d.isoformat(), "weekday": d.strftime("%a"), "expected": round(float(np.mean(vals)), 3), "working_day": True,
                    "best_hour": ws + int(np.argmax(vals))})
    return out


def prediction_report(db: Session, user: User) -> dict:
    ctx = get_context(db, user)
    return {"model": ctx.model_type, "samples": ctx.n_samples, "r2_holdout": None if ctx.r2 is None else round(ctx.r2, 3),
            "data_weight": round(ctx.weight, 2), "heatmap": heatmap(db, user), "windows": windows(db, user), "forecast": forecast(db, user),
            "note": "Blends a circadian prior with a model trained on your own tracked time; improves as you log more focus data."}
