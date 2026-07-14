---
name: training-analysis
description: Analyze running records from the selected Garmin or Strava activity primary, recovery/sleep from the selected Garmin or WHOOP recovery primary, race or workout retrospectives, heart-rate zones, and overtraining signals. Use when the user asks to analyze a run, compare a workout to plan, check today's recovery or readiness before training, interpret HR zones, review VO2max/HRV/RHR trends, prepare evidence for a running-pace calibration, quantify training load, predict a race or 5K time, decide whether to adjust training load, or assess weather/heat impact on an outdoor run.
---

# Training Analysis

## Workflow

1. Read `athlete/profile.md`, `athlete/quirks.md`, `athlete/data-sources.json`, and `athlete/pace-state.json` first. If the profile exists but either typed state file is absent, invoke `coach-init` in infra migration mode to add blank infrastructure state without changing the profile or coaching values, then resume. Resolve relative dates in the profile's timezone. Produce user-facing output in the profile's language.
2. Find the matching weekly plan in `plan/week-*.md` when the question references planned training.
3. Load only the references needed for the task:
   - Shared report shape and evidence requirements: `references/reporting-standards.md`
   - Workout-type-specific checks: `references/scenario-checklists.md`
   - Garmin/Strava analysis routing and provider-specific metrics: `references/provider-analysis.md`
   - Heart-rate zones and workout intensity: `references/heart-rate-zones.md`
   - Data access routing, availability limits, and provider-failure playbooks: `references/data-sources.md` plus the `data-access` skill
   - Morning readiness gate, fatigue, overtraining, niggles: `references/overtraining.md`
   - EF, decoupling, HR price, 80/20 audit, interval dwell, field tests: `references/derived-metrics.md`
   - TRIMP/rTSS/sRPE, monotony & strain, CTL/ATL/TSB, ACWR: `references/training-load.md`
   - Race/test prediction, taper, test-day protocol, re-anchoring: `references/race-prediction.md`
   - In-run fueling, hydration, weight-cut/energy-availability: `references/fueling.md`
   - Run time window, GPS location, hourly weather, heat acclimation: `references/weather-context.md`
   - Margin / relative intensity (LSD and weekly reviews ONLY): `references/margin-relative-intensity.md`
4. Use `data-access` to pull the most detailed verified normalized workout data from `routing.activity_primary` before concluding. The selected primary automatically chooses the provider analysis path in `references/provider-analysis.md`; do not ask the user to choose an analysis style. Never query an enabled non-primary provider to supplement or replace it:
   - Activity details for distance, pace, heart rate, power, elevation, calories, and gear.
   - Laps or planned repetitions for segment-by-segment execution quality. Use canonical `start_local`; when Strava is primary and its summary timezone is unreliable, use lap 1 `start_date_local`.
   - Streams when needed for HR drift, pace stability, power stability, late-workout fade, or rep verification (lap keys undercount reps — count from the HR stream).
   - For outdoor runs being compared across dates, or with unexplained HR/pace behavior: the run's time window, `latlng` location, and hourly weather per `references/weather-context.md`.
5. Establish the intended workout from the matching plan. If no plan exists, infer the most likely scenario from the activity structure and label it as inferred.
6. Run the shared scenario checklist, then the selected provider's analysis path. Provider differences change the available evidence, not the report's coaching framework.
7. Compare execution against the plan, HR zones, and recovery state.
8. Produce the shared report and always finish with the Coach Summary in `references/reporting-standards.md`.

For full weekly retrospectives use the `weekly-retro` skill (it drives this skill for per-run drilldowns); for generating next week's plan use `weekly-plan-gen`. For a one-time, self-contained Week 1-12 program use `generate-running-plan` only when the user explicitly requests that separate artifact.

## Pace-calibration evidence

When a race, standardized test, comparable same-domain workout trend, or a provisional validation session may change a numerical hard-session prescription:

1. Analyze the session normally, then build one `recalibrate-running-paces` evidence record for exactly one prescription domain and target surface. Preserve the exact benchmark definition; do not relabel a device estimate, field test, LT2, critical speed, or treadmill result as another construct.
2. Include the reviewed work-segment pace rather than whole-run pace, protocol/surface/environment comparability, completion, named RPE scale, form/pacing, pain/illness, and 24-hour/48-hour recovery when known. Missing observations remain unknown and cannot become GREEN.
3. Invoke `recalibrate-running-paces` for the decision. This skill supplies evidence; it never activates, rolls back, or marks a prescription stale by itself.
4. Treat race-prediction or device-derived cross-domain values as candidates only. A better race or test result may validate its own capability anchor while its derived workout prescription remains provisional.

## Morning Readiness Check (today's recovery)

When the user asks about today's recovery or readiness ("check today's recovery", "how am I doing today", "should I train today"):

1. Determine whether today's planned session has already been run (query canonical activities through `data-access`, then check today's row in the current week plan). The same trigger phrase takes either branch — trained-or-not decides, not the wording.
2. Not yet trained → run the canonical gate in `references/overtraining.md`: pull raw RHR/HRV/sleep from the selected recovery primary, judge against that provider's own rolling baselines, ask the 15-second subjective items if the user hasn't volunteered them, read today's planned session and its gate row from the week plan, and output a green/amber/red verdict with a concrete action for today's session. The gate procedure also depends on the live re-baseline check in `references/heart-rate-zones.md` and provider handling in `references/data-sources.md`; for an outdoor session, today's hourly weather (`references/weather-context.md`) may shape the ACTION (timing, heat framing) — never the verdict.
3. Already trained → no gate verdict. Do both halves of a normal recovery read: (a) recovery-state read — raw RHR/HRV/sleep vs their own baselines, reported as state, not run through the verdict table; (b) analysis of the completed session per Reporting Standards.
4. This check is strictly user-initiated. Never run it proactively, on a schedule, or bundled into an unrelated analysis.

## Reporting Standards

Use `references/reporting-standards.md` for every completed-run analysis and `references/scenario-checklists.md` for the identified workout type. These standards apply identically whether Garmin or Strava is primary; provider-specific sections appear only when their required fields are verified.

## Quirk accrual

**Quirk accrual:** when analysis reveals a reproducible personal pattern — a route quirk, device limitation, schedule reality, or account-level data gap — propose recording it in `athlete/quirks.md` (date, pattern, evidence, how to apply), get the user's confirmation, then append it. Read quirks before every analysis.

## Guardrails

- Do not judge training quality from overview metrics alone.
- Do not use watch/app automatic HR zones when they conflict with the profile's HRR zones (device-default resting HR is a common error source).
- Follow the active provider adapter's HRV/sleep quirks. Do not compare unlike HRV definitions or change recovery provider without an explicit re-baseline.
- If the selected activity primary is unavailable, report the missing evidence; do not silently switch to another enabled provider. Changing it requires an explicit user choice.
- Do not gate training decisions on WHOOP Recovery %, Garmin Training Readiness, or another proprietary composite — use raw RHR/HRV/sleep vs baselines per `references/overtraining.md`.
- Treadmill/indoor runs: pace and distance are unreliable — judge by HR/RPE, set speed by HR, never trend indoor paces.
- Scheduling preferences in the profile are plan defaults, not a yardstick for executed training. Never label an executed session (a same-day run+strength, an off-default two-a-day) a violation — report it neutrally and note a load or recovery consequence only if a real one exists.
- Do not attribute pace or HR differences to weather from seasonal assumptions; query hourly data for the actual run window and location first.
- Do not trend single watch VO2max readings from hot days, treadmill runs, or interval-only days; cross-anchor the trend per `references/data-sources.md`.
- Never present ACWR as an injury predictor; it is descriptive only (`references/training-load.md`).
- Treat every dated value in the references and the profile (threshold anchors, resting/max HR, zone table, worked examples) as a snapshot of when it was written. When a source-of-truth pointer exists, fetch the current value at analysis time; never analyze against a snapshot number without checking for a newer calibration.
- Numerical hard-session prescriptions come only from the active validated entry for the matching domain and surface in `athlete/pace-state.json`. Never copy a provisional candidate into ordinary training or use one domain's evidence to update another.
