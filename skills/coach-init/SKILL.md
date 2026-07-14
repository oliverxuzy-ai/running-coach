---
name: coach-init
description: Cold-start onboarding for the running-coach system. Use when a user wants to set up the training workspace for the first time, connect or probe Garmin/Strava/WHOOP, build their athlete profile from available history, or generate their first week plan. Triggers include /running-coach:coach-init in Claude Code, $running-coach:coach-init in Codex, 'set up my training system', and 'onboard me'.
---

# Coach Init

Cold-start onboarding. This is the system's entry point: it builds the athlete's data **workspace** — the folder every other skill reads and writes. The plugin holds methodology and is read-only; ALL personal facts live in the workspace, primarily `athlete/profile.md`, `athlete/quirks.md`, `athlete/data-sources.json`, and `athlete/pace-state.json`.

Run the five phases in order. Two hard invariants across all of them:

- **Never block.** Every branch must end with a usable profile. Manual entry at LOW confidence is the final fallback — a re-baseline rule then corrects each LOW value from real data.
- **The first plan never steps volume up.** Week 1 is anchored to observed current volume with no increase (`weekly-plan-gen` first-week rule).

Templates live in `templates/` (`profile-template.md`, `quirks-template.md`, `data-sources-template.json`, `workspace-agent-md.md`) plus `recalibrate-running-paces/references/pace-state-template.json`; the import parser is `scripts/parse_imports.py`, and the non-destructive legacy helper is `scripts/migrate_workspace.py`. Throughout, `<plugin>` = this plugin's root, `<workspace>` = the athlete's target workspace directory. Use the `data-access` skill for every MCP discovery, fetch, primary-source selection, normalization, and provenance step.

## What this builds

```
<workspace>/
  CLAUDE.md                     # identical host adapter, from workspace-agent-md.md
  AGENTS.md                     # identical host adapter, from workspace-agent-md.md
  athlete/
    profile.md                  # from profile-template.md, every placeholder filled
    quirks.md                   # from quirks-template.md, with the capability probe result
    data-sources.json           # verified providers, capabilities, and routing (no secrets)
    pace-state.json             # active validated + provisional pace state by domain/surface
    imports/                    # drop FIT / Apple Health export.xml / CSV here
      baseline-history.json     # only if the import path was used
  plan/                         # weekly-plan-gen writes week-<start>-<end>.md here
  record/
    plan-execution/             # empty; retros land here
    pace-calibration/           # empty; auditable pace decisions land here
    niggle-log.md               # header only, seeded from the injury interview
  model/                        # optional; fitness-history.json + params.json if seeded
```

## Phase 1 — Environment check

1. **Resolve the workspace directory.** Take it from the invocation message or command arguments if given, otherwise ask. If `<workspace>/athlete/profile.md` already exists, enter **infra migration mode** instead of overwriting or re-running the interview. Run `python3 <plugin>/skills/coach-init/scripts/migrate_workspace.py <workspace>` (pass the profile language/timezone only if both host instruction files are absent). This helper preserves the profile, quirks, plans, records, existing provider state, any legacy cache, and every coaching value; it only creates missing host twins and the blank typed state when absent. Then apply the provider consent/probe below to create or refresh `athlete/data-sources.json`, transition-validate any refresh against the last accepted file per `data-access`, summarize the migration, and stop unless the user explicitly requested a re-baseline. Otherwise confirm the directory is empty or the user is happy to have the layout above created inside it.
2. **Select, then discover and probe providers through `data-access`.** Inspect tool availability without fetching athlete data. Ask which available Garmin, Strava, and WHOOP providers this workspace may use (providers explicitly named in the invocation count as the initial choice), record that choice in `routing.enabled_providers`, and make cheap read-only identity/connection calls only for those selected providers. A globally registered server is not consent. Tool presence alone is not authentication. Mark unselected providers `not_selected`; record `healthy`, `unauthorized`, `unavailable`, or `degraded` plus verified capabilities for selected providers. Do not record account PII, credentials, absolute commands, or host-specific tool names.
3. **Choose routing from verified capabilities.**
   - If one or more enabled Garmin/Strava providers is `healthy` or `degraded` with verified `activity.list`, require the user to select exactly one activity primary before final validation, even if only one is usable. Do not infer the choice from provider order. Set `activity_primary=null` and `activity_discovery=[]` only when no enabled activity provider is usable; a WHOOP-only workspace follows the import/manual path for activities.
   - Set `activity_discovery=[activity_primary]` only when that provider is `healthy` or `degraded` with verified `activity.list`; otherwise keep the user's `activity_primary` choice, set discovery to `[]`, and report degraded activity access. Missing summaries/laps/streams are named detail limitations, not reasons to use another enabled provider.
   - Only the activity primary may be queried for activity lists, details, laps, streams, location, weather, or gear. Never query or fill fields from an enabled non-primary activity provider. Switching primary requires a fresh explicit user choice; no outage triggers automatic fallback.
   - Ask the user to choose at most one recovery primary from enabled Garmin/WHOOP providers; recommend the source with the more continuous verified window. This is independent of the activity primary. Retain an existing explicit recovery-primary choice and its metric definitions through an outage; never auto-switch it. Strava cannot be the recovery primary, and Garmin/WHOOP daily series are never spliced.
   - WHOOP calls remain SERIAL — never fire two WHOOP calls in one tool block (see `data-access/references/whoop.md`).
4. **Degrade without blocking.** If no live activity provider has verified usable activity-list access, explain that detailed activity analysis is unavailable and offer import/manual history in Phase 3. If no recovery provider has ~14 usable days, state that the objective autonomic inputs to the morning gate are unavailable; use the existing subjective-only gate (Hooper-style 15-second check + niggles) until a continuous device baseline exists.

## Phase 2 — Pull history

Pull the raw material for the profile through `data-access`. Where device history is shorter than a window, use all available data (minimum ~14 days) and record which window was actually used — never pretend a full window exists.

1. **Normalized activity history, last ~12 weeks.** Fetch only from `activity_primary`, normalize against the validated `athlete/data-sources.json` state with `data-access`, then compute:
   - Weekly volume (km) per week → mean and range; runs per week; longest single run.
   - Pace distribution (rough easy/moderate/hard split) and whether each run carried HR.
   - **Observed max HR**: pull streams for the 2-3 hardest runs (highest intensity / races / intervals) and take the peak HR seen. This is the preferred max-HR source; the age formula is only a fallback.
2. **Selected recovery primary, last 30 days.** Collect that provider's consistent daily RHR metric, nightly HRV, and main overnight sleep as canonical recovery records. Use the provider adapter's exact public MCP fields and business-date rule; WHOOP remains serial and its main sleep must be `nap:false`. A missing nightly value stays missing—never replace it with a weekly average. These feed the unchanged RHR baseline, HRV normal band, and sleep means. Skip this step in subjective-only degraded mode.

## Phase 3 — Compute the initial profile (data-source adapters)

### Recovery-baseline decision table

| Selected recovery-primary history | Action |
|---|---|
| ≥ 14 days | Use that provider's continuous RHR baseline, HRV baseline + CV, and sleep means; retain provider + metric definition. |
| < 14 days or absent | Offer the user a choice — never block: |

When recovery history is thin or absent, present both options and let the user pick:

- **(a) Available data + manual entry.** Build the profile from canonical activity history (and anything the user states directly), mark every unmeasured autonomic value **LOW confidence**, and rely on the re-baseline rule to correct it once device history accrues.
- **(b) Import files.** Ask the user to drop FIT / Apple Health `export.xml` / CSV files into `<workspace>/athlete/imports/`, then run:

  ```
  python3 <plugin>/skills/coach-init/scripts/parse_imports.py <workspace>/athlete/imports/* -o <workspace>/athlete/imports/baseline-history.json
  ```

  Read the `summary` block of the output and use it directly: `rhr_baseline_30d`, `hrv_baseline`, `hrv_cv`, `hrv_type` (SDNN vs RMSSD — never compare across device types), `sleep_mean_7d`, `sleep_mean_30d`, `max_hr_observed`, `window_days`, and surface any `warnings`. Values sourced this way are confidence = **imported**.

Either way you end with a usable profile.

### Compute the profile values

- **Resting HR** = selected recovery-primary/imported 30-day baseline if available; else the user's stated resting HR (LOW). Record provider, exact provider-native metric source, and window; keep one metric path throughout the baseline.
- **Max HR** = observed peak from Phase 2 streams (confidence = measured) when available; else the age formula `208 − 0.7 × age` (confidence = LOW; flag "update on first observed race/test peak").
- **HRR / Karvonen zone table.** Compute each boundary as `restingHR + percent × (maxHR − restingHR)`; **round boundaries DOWN** (last bpm inside a zone = `floor(boundary)`); the Easy/LSD hard cap = `floor(70% boundary) + 1`. Bands: Z1 <60, Z2 60-70, Z3 70-80, Z4 80-90, Z5 90-100. Method reference: `training-analysis/references/heart-rate-zones.md`. Fill the zone table in `profile-template.md`.
- **Threshold records.** LTHR = a physiological LT2 landmark (from a race/hard-effort HR if available), never a tempo ceiling. A recent same-domain race/test or sustained workout may seed a capability/candidate evidence record for `recalibrate-running-paces`; it never directly becomes an active workout prescription. Show only a dated display snapshot in the profile. The canonical prescription state is `athlete/pace-state.json`; absent validated state, Week 1 uses an allowed RPE/form fallback.
- **Current capacity.** Fill weekly volume (mean + range), runs/week, longest recent run, and intensity tolerance from canonical activities — cite the actual recent interval/tempo sessions as evidence, or write "none — Z2-only start" if there are none.
- **Capability probe.** Verify activity list/details/laps/HR/pace/power/location only on the selected activity primary; do not fetch an enabled non-primary provider's activities merely to verify it. Verify recovery RHR/HRV/sleep only along the selected Garmin-or-WHOOP recovery route. Keep tool-only capabilities `advertised` until a permitted real call proves them. Write full state to `athlete/data-sources.json` and a short human-readable summary to `quirks.md`. Analyze only within demonstrated account and per-activity capabilities.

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
   - `athlete/data-sources.json` from `data-sources-template.json`: set `probed_at`, `routing.enabled_providers`, the explicit `activity_primary`, its derived zero-or-one-item `activity_discovery`, every provider/capability state, and the independent `recovery_primary`, using real JSON arrays/nulls (never string placeholders). Mark unselected providers `not_selected` with all capabilities `missing`, store no secrets, and run `data-access/scripts/validate_state.py` before continuing. On refresh, validate a separate candidate with `--previous`; pass a primary-change authorization flag only after that exact user choice.
   - `athlete/pace-state.json` from `recalibrate-running-paces/references/pace-state-template.json`. Keep it blank unless eligible same-domain evidence was actually assessed by `recalibrate-running-paces`; never promote an inferred or legacy pace to validated during file creation.
   - `<workspace>/CLAUDE.md` and `<workspace>/AGENTS.md` as identical copies of `workspace-agent-md.md` ({LANG}/{TZ} filled). This lets the same athlete workspace open in Claude Code or Codex later without re-onboarding.
   - Create empty `record/plan-execution/` and `record/pace-calibration/`, and `record/niggle-log.md` with its header + any niggle seeded in Phase 4.
   - Create `athlete/imports/` (with `baseline-history.json` if the import path was used). Do not create or use `athlete/cache/activity-index.json`; a legacy cache, if already present, remains untouched.
2. **Warning-signature scan.** Scan the pulled/imported window for the default signature (sustained RHR rise + HRV downtrend + a performance/VO2max plateau-then-drop over the same window, per `overtraining.md`). If candidates appear, **describe them and get the user's confirmation before writing** them into the profile's Warning Signature section. If none, leave the "none yet — default signature applies" line.
3. **Generate Week 1.** Invoke `weekly-plan-gen`. No retro exists, so its first-week rule fires: volume = observed current weekly volume (**no step-up**); LSD ≤ recent longest + 10%; quality only with demonstrated intensity tolerance; beginners start Z2-only; honor every Injury & Safety Cap and Schedule Constraint; surface open decisions first. The plan lands in `plan/`.
4. **Optional model seed.** If the user has watch VO2max readings or race results, seed `model/fitness-history.json` (points in the priority order in `fitness-model`) and offer `fitness-model` calibration (writes `model/params.json`). Skip cleanly if there is nothing to seed.
5. **Print the usage one-pager** — how to ask for daily run analysis; that the morning readiness gate is user-initiated only (asked before today's session, never proactive); the weekly rhythm (weekly-retro → recalibrate-running-paces when triggered → weekly-plan-gen); where personal facts live (`athlete/profile.md`, `athlete/quirks.md`, `athlete/data-sources.json`, and `athlete/pace-state.json`); and how quirks accrue (proposed during analysis, confirmed, then appended). Explain that `generate-running-plan` is a separate, explicit opt-in skill for a one-time self-contained Week 1-12 program: it asks for additional planning inputs and is not run automatically by onboarding or the weekly loop.

## Safety rails

- **First plan never steps volume up.** Week 1 volume = observed current weekly volume; increases start only after the first real retro.
- **Never block.** If every data source is thin, still produce a complete profile via manual entry at LOW confidence — the re-baseline rules below recover accuracy as data arrives.
- **WHOOP calls are always SERIAL.** One call at a time; never parallel. Other providers follow the bounded concurrency declared by `data-access`.
- **One activity primary only.** All live activity totals and completion judgments consume normalized records from the user's selected Garmin-or-Strava primary. Never union, supplement, or silently fail over to another provider.
- **Never mix recovery baselines.** Garmin and WHOOP daily HRV/RHR/sleep stay in separate series; switching primary requires an explicit re-baseline.
- **Get consent before writing inferred facts** (the warning signature especially).
- **No cross-device HRV mixing** — SDNN and RMSSD are never compared as absolutes; carry `hrv_type` through.

## LOW-confidence values and how each self-corrects

List these explicitly to the user at the end of onboarding, each with its self-correction rule (all re-baseline mechanics live in `training-analysis/references/heart-rate-zones.md`):

- **Resting HR (if user-reported / thin history).** Self-corrects: once the device 30-day rolling RHR baseline moves ≥ 3 bpm from the profile value, recompute the zone table and update the effective date; propagate to the week plan's gate table.
- **Max HR (age-formula fallback).** Self-corrects: the first observed race/test peak above the current max HR replaces it and triggers a full zone-table recompute + effective-date update.
- **HRR zone table.** Derived from RHR + max HR — it inherits their LOW flag and is recomputed whenever either re-baselines (propagation rule in `heart-rate-zones.md`).
- **Threshold pace snapshot (if present).** Self-corrects through `recalibrate-running-paces`: new same-domain evidence opens an assess/validate decision, faster prescriptions remain provisional until a controlled trial passes, and only `athlete/pace-state.json` supplies the active value.
- **HRV baseline / normal band (degraded mode).** Self-corrects: once ≥ 14 days of continuous HRV from one selected recovery provider exist, compute the 30-60-day mean ± 0.5 × CV band and switch the morning gate from subjective-only back to the full autonomic gate.
- **Current capacity / intensity tolerance.** Self-corrects: the first weekly retro replaces the onboarding estimate with landed, measured volume and demonstrated intensity tolerance.
