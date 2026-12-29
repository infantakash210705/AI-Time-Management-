# AI / ML validation report

Generated 2026-12-29 04:14 UTC by `backend/scripts/validate_models.py` on the seeded demo data (4 personas, 56 days).
The demo data is synthetic but follows realistic patterns; these numbers prove the pipeline works end to end, not real-world accuracy.

## 1. Activity categoriser (TF-IDF + logistic regression)

* ML model only, 5-fold cross-validated accuracy on 252 distinct hand-written phrases (13 classes, ~19 per class): **67.8%** (+/- 2.5%) - small training set, so it keeps improving as users correct entries
* Hold-out set of 40 unseen window titles / task phrases - ML model alone: **39/40 (98%)**
* Same hold-out with the shipped hybrid (known-app keyword layer + ML): **39/40 (98%)**
* Caveat: the hold-out phrases were written by the developer, not collected from independent users, so the hold-out figures are optimistic. Treat the cross-validated number as the conservative estimate and re-measure on real corrected entries (Admin > Retrain models).

  * miss: 'online course on kubernetes basics' expected Learning, got Development

## 2. Productivity prediction (GradientBoosting vs circadian prior)

| Persona | Samples | R2 model (hold-out) | R2 prior only | Detected best window | True generating peak |
|---|---|---|---|---|---|
| Arjun | 322 | 0.59 | 0.42 | 09:00-13:00 | 09:00-12:00 (late-morning peak in seed) |
| Priya | 433 | 0.73 | 0.65 | 09:00-13:00 | 09:00-12:00 (late-morning peak in seed) |
| Karthik | 261 | 0.84 | -0.16 | 09:00-13:00 | 09:00-12:00 (late-morning peak in seed) |

## 3. Anomaly detection on personas with known ground truth

| Persona | Ground truth | Status | Burnout risk | Procrastination risk | Correct |
|---|---|---|---|---|---|
| Arjun Rao | healthy | healthy | 2 | 2 | yes |
| Priya Nair | burnout | at_risk | 85 | 0 | yes |
| Karthik Iyer | procrastination | at_risk | 0 | 100 | yes |
| Divya Menon | healthy (little data) | healthy | 0 | 0 | yes |

**4/4 personas classified correctly** (type of problem and severity).

## 4. Scheduler vs naive 'earliest free slot' baseline

Same tasks, same meetings, same working hours. Productivity = model-predicted focus level of the hours used (higher is better).

| Persona | AI productivity | Naive productivity | Gain | Conflicts | Deadline violations | Runtime |
|---|---|---|---|---|---|---|
| Arjun Rao | 0.64 | 0.53 | +20% | 0 | 0 | 0.04 s |
| Priya Nair | 0.56 | 0.55 | +2% | 0 | 0 | 0.02 s |
| Karthik Iyer | 0.68 | 0.53 | +28% | 0 | 0 | 0.03 s |

Gain is small or negative for people who are already overloaded (Priya): there is simply no spare peak time, and light tasks are deliberately placed in low-energy hours. Impossible deadlines are reported as at-risk instead of being overbooked (see `test_scheduler_flags_impossible_deadlines_instead_of_overbooking`).
