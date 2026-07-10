---
name: coach-init
description: Cold-start onboarding for the running-coach system. Use when a user wants to set up the training workspace for the first time, connect Strava/WHOOP, build their athlete profile from history, or generate their first week plan. Triggers: /running-coach:coach-init, 'set up my training system', 'onboard me'.
---

# Coach Init

Cold-start onboarding. This is the system's entry point: it builds the athlete's data **workspace** — the folder every other skill reads and writes. The plugin holds methodology and is read-only; ALL personal facts live in the workspace, primarily `athlete/profile.md` and `athlete/quirks.md`.

Run the five phases in order. Two hard invariants across all of them:

- **Never block.** Every branch must end with a usable profile. Manual entry at LOW confidence is the final fallback — a re-baseline rule then corrects each LOW value from real data.
- **The first plan never steps volume up.** Week 1 is anchored to observed current volume with no increase (`weekly-plan-gen` first-week rule).

Templates live in `templates/` (`profile-template.md`, `quirks-template.md`, `workspace-claude-md.md`); the import parser is `scripts/parse_imports.py`. Throughout, `<plugin>` = this plugin's root, `<workspace>` = the athlete's target workspace directory.

## What this builds

```
<workspace>/
  CLAUDE.md                     # from workspace-claude-md.md, {LANG}/{TZ} filled
  athlete/
    profile.md                  # from profile-template.md, every placeholder filled
    quirks.md                   # from quirks-template.md, with the capability probe result
    imports/                    # drop FIT / Apple Health export.xml / CSV here
      baseline-history.json     # only if the import path was used
  plan/                         # weekly-plan-gen writes week-1.md here
  record/
    plan-execution/             # empty; retros land here
    niggle-log.md               # header only, seeded from the injury interview
  model/                        # optional; fitness-history.json + params.json if seeded
```

## Phase 1 — Environment check

1. **Resolve the workspace directory.** Take it from `$ARGUMENTS` if given, otherwise ask. If `<workspace>/athlete/profile.md` already exists, this is NOT a cold start — stop and offer a re-baseline/refresh instead of overwriting. Otherwise confirm the directory is empty or the user is happy to have the layout above created inside it.
2. **Probe Strava (HARD dependency).** Make one cheap call — the athlete-profile / connection-check tool. If it fails, is unauthorized, or returns nothing: **STOP.** Strava is required; there is no degraded path without it. Point the user at the plugin README setup guide (how to connect Strava), and offer to walk them through it step by step. Do not proceed to Phase 2 until Strava answers.
3. **Probe WHOOP (soft dependency).** Make one cheap call (e.g. profile or today). **All WHOOP calls are SERIAL — never fire two WHOOP calls in one tool block** (the refresh token is single-use and rotates; parallel calls race and all but the first fail with "Failed to refresh token"; see `training-analysis/references/data-sources.md`).
   - WHOOP present and responsive → note it; full autonomic gate is available.
   - WHOOP missing, unauthorized, or thin (< ~14 days of history) → **degraded mode.** State exactly what is lost: the objective autonomic inputs to the morning gate (overnight RHR and HRV baselines). Recovery decisions will run in the subjective-only mode of the gate (Hooper-style 15-second check + niggles) per `training-analysis/references/overtraining.md`, until enough device history accrues. In this branch you MUST offer the import-file path in Phase 3 so at least a baseline history can be reconstructed.

## Phase 2 — Pull history

Pull the raw material for the profile. Where device history is shorter than a window, use all available data (minimum ~14 days) and record which window was actually used — never pretend a full window exists.

1. **Strava, last ~12 weeks.** Compute:
   - Weekly volume (km) per week → mean and range; runs per week; longest single run.
   - Pace distribution (rough easy/moderate/hard split) and whether each run carried HR.
   - **Observed max HR**: pull streams for the 2-3 hardest runs (highest intensity / races / intervals) and take the peak HR seen. This is the preferred max-HR source; the age formula is only a fallback.
2. **WHOOP, last 30 days (SERIAL, one call at a time).** Collect overnight RHR, HRV (RMSSD), and sleep (main non-nap sleep only — use the sleep collection and pick `nap:false`). These feed the RHR baseline, HRV normal band, and sleep means. Skip this step in degraded mode.

## Phase 3 — Compute the initial profile (data-source adapters)

### Baseline-source decision table

| WHOOP history | Action |
|---|---|
| ≥ 14 days | Use WHOOP for RHR baseline, HRV baseline + CV, and sleep means. |
| < 14 days or absent | Offer the user a choice — never block: |

When WHOOP is thin or absent, present both options and let the user pick:

- **(a) Available data + manual entry.** Build the profile from Strava (and anything the user states directly), mark every unmeasured autonomic value **LOW confidence**, and rely on the re-baseline rule to correct it once device history accrues.
- **(b) Import files.** Ask the user to drop FIT / Apple Health `export.xml` / CSV files into `<workspace>/athlete/imports/`, then run:

  ```
  python3 <plugin>/skills/coach-init/scripts/parse_imports.py <workspace>/athlete/imports/* -o <workspace>/athlete/imports/baseline-history.json
  ```

  Read the `summary` block of the output and use it directly: `rhr_baseline_30d`, `hrv_baseline`, `hrv_cv`, `hrv_type` (SDNN vs RMSSD — never compare across device types), `sleep_mean_7d`, `sleep_mean_30d`, `max_hr_observed`, `window_days`, and surface any `warnings`. Values sourced this way are confidence = **imported**.

Either way you end with a usable profile.

### Compute the profile values

- **Resting HR** = WHOOP/imported 30-day baseline if available; else the user's stated resting HR (LOW). Record source + window.
- **Max HR** = observed peak from Phase 2 streams (confidence = measured) when available; else the age formula `208 − 0.7 × age` (confidence = LOW; flag "update on first observed race/test peak").
- **HRR / Karvonen zone table.** Compute each boundary as `restingHR + percent × (maxHR − restingHR)`; **round boundaries DOWN** (last bpm inside a zone = `floor(boundary)`); the Easy/LSD hard cap = `floor(70% boundary) + 1`. Bands: Z1 <60, Z2 60-70, Z3 70-80, Z4 80-90, Z5 90-100. Method reference: `training-analysis/references/heart-rate-zones.md`. Fill the zone table in `profile-template.md`.
- **Threshold anchors.** LTHR = a physiological LT2 landmark (from a race/hard-effort HR if available), never a tempo ceiling. **Threshold pace anchor**, in priority order: (1) a recent race → derive per `training-analysis/references/race-prediction.md`; else (2) the hardest recent sustained effort's pace; else (3) leave it "unset — first threshold session will calibrate". Mark it PROVISIONAL; note that at analysis time the newest completed week's retro checklist overrides this line.
- **Current capacity.** Fill weekly volume (mean + range), runs/week, longest recent run, and intensity tolerance — cite the actual recent interval/tempo sessions as evidence, or write "none — Z2-only start" if there are none.
- **Account capability probe.** Check whether this Strava account returns cadence streams, device power (`device_watts`), and per-activity `latlng` (per `data-sources.md`). Record yes/no for each into the "Data availability" line of `quirks.md`. Analyze only within demonstrated capabilities — never promise a metric the account has not shown.

## Phase 4 — Interview

Fill what the data cannot. Ask **one topic at a time** — confirm, don't interrogate. Anything the data already answered (volume, HR, device history start), confirm it rather than re-asking.

Topics:

1. **Goals** — target race + distance + date, or a general goal. (This also feeds the fitness-model goal.)
2. **Schedule** — days available, preferred long-run day, two-a-day tolerance. Frame these explicitly as plan-generation defaults, NOT a yardstick for judging executed training.
3. **Injury** — history and any current niggles. Seed `record/niggle-log.md` (region, severity 0-3, warms-up-vs-worsens, context) and set any active Injury & Safety Cap the user reports.
4. **Equipment & environment** — devices, treadmill share, usual routes, climate.
5. **Sleep & lifestyle** — chronotype and typical sleep window/hours.
6. **Output preferences** — response language ({LANG}) and units (km/mi), plus timezone ({TZ}).

## Phase 5 — Generate

1. **Write the workspace files** from the templates, filling every placeholder (no `{...}` slot left unfilled):
   - `athlete/profile.md` from `profile-template.md`.
   - `athlete/quirks.md` from `quirks-template.md` (capability-probe line filled; entries "(none yet)").
   - `<workspace>/CLAUDE.md` from `workspace-claude-md.md` ({LANG}/{TZ} filled).
   - Create empty `record/plan-execution/`, and `record/niggle-log.md` with its header + any niggle seeded in Phase 4.
   - Create `athlete/imports/` (with `baseline-history.json` if the import path was used).
2. **Warning-signature scan.** Scan the pulled/imported window for the default signature (sustained RHR rise + HRV downtrend + a performance/VO2max plateau-then-drop over the same window, per `overtraining.md`). If candidates appear, **describe them and get the user's confirmation before writing** them into the profile's Warning Signature section. If none, leave the "none yet — default signature applies" line.
3. **Generate Week 1.** Invoke `weekly-plan-gen`. No retro exists, so its first-week rule fires: volume = observed current weekly volume (**no step-up**); LSD ≤ recent longest + 10%; quality only with demonstrated intensity tolerance; beginners start Z2-only; honor every Injury & Safety Cap and Schedule Constraint; surface open decisions first. The plan lands in `plan/`.
4. **Optional model seed.** If the user has watch VO2max readings or race results, seed `model/fitness-history.json` (points in the priority order in `fitness-model`) and offer `fitness-model` calibration (writes `model/params.json`). Skip cleanly if there is nothing to seed.
5. **Print the usage one-pager** — how to ask for daily run analysis; that the morning readiness gate is user-initiated only (asked before today's session, never proactive); the weekly rhythm (weekly-retro → weekly-plan-gen); where personal facts live (`athlete/profile.md` + `athlete/quirks.md`); and how quirks accrue (proposed during analysis, confirmed, then appended).

## Safety rails

- **First plan never steps volume up.** Week 1 volume = observed current weekly volume; increases start only after the first real retro.
- **Never block.** If every data source is thin, still produce a complete profile via manual entry at LOW confidence — the re-baseline rules below recover accuracy as data arrives.
- **WHOOP calls are always SERIAL.** One call at a time; never parallel.
- **Get consent before writing inferred facts** (the warning signature especially).
- **No cross-device HRV mixing** — SDNN and RMSSD are never compared as absolutes; carry `hrv_type` through.

## LOW-confidence values and how each self-corrects

List these explicitly to the user at the end of onboarding, each with its self-correction rule (all re-baseline mechanics live in `training-analysis/references/heart-rate-zones.md`):

- **Resting HR (if user-reported / thin history).** Self-corrects: once the device 30-day rolling RHR baseline moves ≥ 3 bpm from the profile value, recompute the zone table and update the effective date; propagate to the week plan's gate table.
- **Max HR (age-formula fallback).** Self-corrects: the first observed race/test peak above the current max HR replaces it and triggers a full zone-table recompute + effective-date update.
- **HRR zone table.** Derived from RHR + max HR — it inherits their LOW flag and is recomputed whenever either re-baselines (propagation rule in `heart-rate-zones.md`).
- **Threshold pace anchor (PROVISIONAL).** Self-corrects: the newest completed week's retro checklist overrides it; re-anchor after any threshold block, race, or time trial, preferring the newest field evidence.
- **HRV baseline / normal band (degraded mode).** Self-corrects: once ≥ 14 days of device HRV exist, compute the 30-60-day mean ± 0.5 × CV band and switch the morning gate from subjective-only back to the full autonomic gate.
- **Current capacity / intensity tolerance.** Self-corrects: the first weekly retro replaces the onboarding estimate with landed, measured volume and demonstrated intensity tolerance.
