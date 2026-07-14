---
name: fitness-model
description: Calibrate, run, and explain the athlete's fitness forecast (staircase model), and refresh the training dashboard. Use when the user asks for a fitness/VO2max prediction, goal probability, model recalibration, or a dashboard refresh.
---

# Fitness model

The model projects a fitness metric forward as a staircase (plateaus punctuated by
jumps) toward a sampled ceiling, in two regimes: reclaiming a prior peak, then
breaking new ground. All calibration is data — it lives in the workspace, never in
this skill. Read `athlete/profile.md` and `model/fitness-history.json` first; write
every anchor into `model/params.json` (schema in `scripts/model_core.py`).

## Calibration

Derive `model/params.json` from workspace data — never copy another athlete's file:

- `start_value` = the latest point in `model/fitness-history.json`.
- `prior_peak` = the highest historical point. If history shows no prior peak above
  `start_value`, set `prior_peak = start_value` → the model runs as pure new-ground.
- `goal` and `end_date` = the target metric and race/checkpoint date from the profile
  Goals section. Do not invent a goal the athlete has not stated.
- `priors.ceiling` = centered roughly 1.0 above the demonstrated peak, with `sd` wide
  enough to cover age-typical upside (and downside). Tighten only with evidence.
- Weight-loss priors (`priors.wl_target_kg`, `per_kg`, `wl_realize`) = set a nonzero
  target only if the athlete stated a body-composition goal; otherwise leave the target
  prior at 0 so weight contributes nothing.
- Every other prior and dynamics value is adjustable per athlete evidence.
- Record where each anchor came from in `meta.notes` (e.g. "start_value = latest watch
  reading YYYY-MM-DD; prior_peak = race VDOT YYYY-MM-DD"), and set `meta.metric` /
  `meta.calibrated`. This is the honesty trail — the forecast page renders it.

## Fitness history sources

Build `model/fitness-history.json` points in this priority order:

1. Watch VO2max readings (imported via the FIT/import pipeline, or pasted). Apply the
   data-quality discounts in `training-analysis/references/data-sources.md` — hot days,
   treadmill runs, and interval-only days all understate the reading; discount or drop
   them rather than trusting the raw number.
2. Race / time-trial derived VDOT, computed per
   `training-analysis/references/race-prediction.md`. These are the most trustworthy
   anchors when available.
3. Efficiency-factor (EF) trend — corroboration only. Use it to sanity-check direction;
   never enter an EF value as a primary series point.

Tag the strongest points with a `milestone` label so they annotate the forecast chart.

## Run

Requires numpy. From the plugin root:

```
python3 <plugin>/skills/fitness-model/scripts/gen_forecast.py --workspace <workspace>
```

Reads `<workspace>/model/params.json` + `fitness-history.json`, writes
`<workspace>/model/forecast.html` (a Monte-Carlo probability fan), and prints the
P50 / P(goal) / P(reclaim) stats line.

## Honesty rules (mandatory)

Every forecast report must state, up front:

- the **assumptions block** (metric, calibration date, and the `meta.notes` anchors);
- **what would move the estimate most** (e.g. a fresh race result, a real weight change,
  a disruption event);
- the model's **known biases** (EMA measurement lag, ceiling is a sampled guess, the
  disruption model is coarse).

Never present a single number without its band (report P50 with P10–P90). Never lowball
to look safe, and never hand back a black box — if you can't explain a number, don't
publish it.

## Recalibration triggers

Recalibrate when any of these lands: a new meaningful watch reading, a race or
time-trial result, or a real (not day-to-day noise) weight change. On a trigger, update
the affected anchors in `model/params.json` — the single source of truth; the scripts
read it and hold no literals — refresh `meta.calibrated` / `meta.notes`, and rerun the
generator.

The same race or time trial may independently trigger `recalibrate-running-paces`.
Keep the decisions separate: a fitness-history point can update this forecast without
activating a hard-session pace, and this model's probability or goal projection is
never a current-ability prescription.

## Dashboard refresh

Build `dashboard/data/dashboard-data.json` per the contract (keys: `generated`,
`athlete`, `recovery_daily`, `weekly`, `fitness_trend`) from normalized activities supplied by the selected activity primary,
the selected recovery-primary series, and workspace files through `data-access`. If
`dashboard/index.html` is absent, copy `assets/dashboard-template.html`
to it (the template fetches the JSON at runtime; the HTML never changes per athlete).

Staleness rule: when the dashboard comes up, check `generated`. If it is more than 14
days old, say so and offer to refresh — the page shows a red badge, and you must never
present stale numbers as if they were current.
