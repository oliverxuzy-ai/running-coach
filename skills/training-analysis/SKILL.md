---
name: training-analysis
description: Analyze running training records, race or workout retrospectives, heart-rate zones, Strava activity details, Whoop recovery and sleep, and overtraining signals. Use when the user asks to analyze a run, compare a workout to plan, check today's recovery or readiness before training, interpret HR zones, review VO2max/HRV/RHR trends, calibrate the threshold pace anchor, quantify training load, predict a race or 5K time, decide whether to adjust training load, or assess weather/heat impact (temperature, humidity, wind) on an outdoor run.
---

# Training Analysis

## Workflow

1. Read `athlete/profile.md` and `athlete/quirks.md` first. Resolve relative dates in the profile's timezone. Produce user-facing output in the profile's language.
2. Find the matching weekly plan in `plan/week-*.md` when the question references planned training.
3. Load only the references needed for the task:
   - Heart-rate zones and workout intensity: `references/heart-rate-zones.md`
   - Data source quirks, availability limits, and tool-failure playbooks: `references/data-sources.md`
   - Morning readiness gate, fatigue, overtraining, niggles: `references/overtraining.md`
   - EF, decoupling, HR price, 80/20 audit, interval dwell, field tests: `references/derived-metrics.md`
   - TRIMP/rTSS/sRPE, monotony & strain, CTL/ATL/TSB, ACWR: `references/training-load.md`
   - Race/test prediction, taper, test-day protocol, re-anchoring: `references/race-prediction.md`
   - In-run fueling, hydration, weight-cut/energy-availability: `references/fueling.md`
   - Run time window, GPS location, hourly weather, heat acclimation: `references/weather-context.md`
   - Margin / relative intensity (LSD and weekly reviews ONLY): `references/margin-relative-intensity.md`
4. Pull the most detailed available workout data before concluding:
   - Activity details for distance, pace, heart rate, power, elevation, calories, and gear.
   - Laps or planned repetitions for segment-by-segment execution quality; lap 1 `start_date_local` is the authoritative run start time.
   - Streams when needed for HR drift, pace stability, power stability, late-workout fade, or rep verification (lap keys undercount reps — count from the HR stream).
   - For outdoor runs being compared across dates, or with unexplained HR/pace behavior: the run's time window, `latlng` location, and hourly weather per `references/weather-context.md`.
5. Compare execution against the plan, HR zones, and recovery state.
6. Report the conclusion with evidence, not just whole-run averages.

For full weekly retrospectives use the `weekly-retro` skill (it drives this skill for per-run drilldowns); for generating next week's plan use `weekly-plan-gen`.

## Morning Readiness Check (today's recovery)

When the user asks about today's recovery or readiness ("check today's recovery", "how am I doing today", "should I train today"):

1. Determine whether today's planned session has already been run (check Strava/Whoop for a workout today, and today's row in the current week plan). The same trigger phrase takes either branch — trained-or-not decides, not the wording.
2. Not yet trained → run the canonical gate in `references/overtraining.md`: pull Whoop RHR/HRV/sleep, judge against rolling baselines, ask the 15-second subjective items if the user hasn't volunteered them, read today's planned session and its gate row from the week plan, and output a green/amber/red verdict with a concrete action for today's session. The gate procedure also depends on the live re-baseline check in `references/heart-rate-zones.md` and the Whoop handling/playbooks in `references/data-sources.md`; for an outdoor session, today's hourly weather (`references/weather-context.md`) may shape the ACTION (timing, heat framing) — never the verdict.
3. Already trained → no gate verdict. Do both halves of a normal recovery read: (a) recovery-state read — raw RHR/HRV/sleep vs their own baselines, reported as state, not run through the verdict table; (b) analysis of the completed session per Reporting Standards.
4. This check is strictly user-initiated. Never run it proactively, on a schedule, or bundled into an unrelated analysis.

## Reporting Standards

- For workouts with reps or laps, include a per-segment table with pace, HR, power when available, and whether the segment met intent.
- For easy and LSD runs, explicitly check whether average HR stayed in Z2 and whether late drift entered Z3.
- When analyzing an LSD or compiling a weekly review, add EF + decoupling (`references/derived-metrics.md`) and the margin / relative-intensity read (`references/margin-relative-intensity.md`); non-LSD daily single-run reports (easy runs, intervals) skip them.
- For VO2max and threshold work, distinguish intended hard-segment HR from warmup, cooldown, and recovery intervals, and report dwell seconds (≥ LTHR−2 / > LTHR, from the profile) per `references/derived-metrics.md`.
- For recovery decisions, compare RHR and HRV against the athlete's own device history, not cross-device absolute values.
- For cross-run comparisons, report each run's actual start time, location, and hourly weather window (apparent temperature, humidity, wind), state how much of any gap weather plausibly explains, and note the heat-acclimation state when runs are weeks apart.
- If data is incomplete, state what was checked and what remains uncertain.

## Quirk accrual

**Quirk accrual:** when analysis reveals a reproducible personal pattern — a route quirk, device limitation, schedule reality, or account-level data gap — propose recording it in `athlete/quirks.md` (date, pattern, evidence, how to apply), get the user's confirmation, then append it. Read quirks before every analysis.

## Guardrails

- Do not judge training quality from overview metrics alone.
- Do not use watch/app automatic HR zones when they conflict with the profile's HRR zones (device-default resting HR is a common error source).
- Do not compare Whoop RMSSD and Apple SDNN as absolute HRV values.
- Do not treat Whoop `get_today` sleep as authoritative until the main non-nap sleep is verified.
- Do not gate training decisions on the Whoop Recovery % composite — use raw RHR/HRV/sleep vs baselines per `references/overtraining.md`.
- Treadmill/indoor runs: pace and distance are unreliable — judge by HR/RPE, set speed by HR, never trend indoor paces.
- Scheduling preferences in the profile are plan defaults, not a yardstick for executed training. Never label an executed session (a same-day run+strength, an off-default two-a-day) a violation — report it neutrally and note a load or recovery consequence only if a real one exists.
- Do not attribute pace or HR differences to weather from seasonal assumptions; query hourly data for the actual run window and location first.
- Do not trend single watch VO2max readings from hot days, treadmill runs, or interval-only days; cross-anchor the trend per `references/data-sources.md`.
- Never present ACWR as an injury predictor; it is descriptive only (`references/training-load.md`).
- Treat every dated value in the references and the profile (threshold anchors, resting/max HR, zone table, worked examples) as a snapshot of when it was written. When a source-of-truth pointer exists, fetch the current value at analysis time; never analyze against a snapshot number without checking for a newer calibration.
