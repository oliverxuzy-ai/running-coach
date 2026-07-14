---
name: weekly-retro
description: Use when the user asks for a weekly training retrospective or execution review (weekly review, retro, how did this week go), when a training week has ended and its plan checklist needs backfilling, or before generating next week's plan.
---

# Weekly Retro

Produce the weekly plan-execution retrospective, backfill the plan file's checklist, and emit the carry-forward block that next week's plan is built from. Drive the `training-analysis` skill for every per-run drilldown.

## Workflow

1. Read `athlete/profile.md`, `athlete/quirks.md`, `athlete/data-sources.json`, and `athlete/pace-state.json` first. If the profile exists but either typed state file is absent, invoke `coach-init` in infra migration mode to add blank infrastructure state without changing the profile or coaching values, then resume. Resolve relative dates and week boundaries in the profile's timezone; produce user-facing output in the profile's language.
2. Resolve the week; find the matching `plan/week-*.md`. If the week isn't over, confirm the user wants a partial retro.
3. Read the plan's day-by-day schedule and post-execution review checklist — the checklist defines what THIS retro must answer (each week's calibration questions differ).
4. Pull the week's data through `data-access`, using `training-analysis` methods throughout:
   - Normalized activities: fetch only from the selected Garmin-or-Strava activity primary, then fetch that same provider's details + laps for every day and verified streams for quality sessions and the LSD (dwell, EF, decoupling per `training-analysis/references/derived-metrics.md`).
   - Selected recovery primary: raw RHR/HRV/sleep for the 7 days, compared only with that provider's own baseline (failure playbooks in `training-analysis/references/data-sources.md`).
   - Weather for the LSD / any anomalous outdoor run per `training-analysis/references/weather-context.md`.
5. Ask the user (don't invent): session RPEs if load will be computed in sRPE, a one-line mood/vigor check, niggle updates (sync `record/niggle-log.md`), body weight, and—when a quality session may calibrate pace—its named RPE scale plus 24-hour and 48-hour recovery/form observations.
6. Compute, per `training-analysis` references:
   - Per-day completion states (table below).
   - Quality-session deep dive: per-rep pace/HR/power, dwell at ≥ LTHR−2 and > LTHR (from the profile), and negative-split verification. When the plan asked for a pace validation, construct same-domain evidence for `recalibrate-running-paces`; do not derive or activate an anchor directly.
   - LSD: Z2 discipline, EF, decoupling %, margin/relative intensity.
   - Weekly 80/20 audit — BOTH calibers, labeled (session count AND time-in-zone).
   - Weekly load, %-change vs prior week, monotony & strain (`training-analysis/references/training-load.md`).
   - Recovery trajectory table (Recovery / HRV / RHR per day) + overtraining signature check (`training-analysis/references/overtraining.md`).
   - Shoe mileage check when a pair is near threshold (`training-analysis/references/data-sources.md`).
7. If the week contains an eligible benchmark, a provisional pace trial, or a mature same-domain trend, invoke `recalibrate-running-paces` in `assess` or `validate` mode for one domain at a time. Save its audit result under `record/pace-calibration/`, then apply it to `athlete/pace-state.json` with that skill's atomic state helper. A missing RPE, form, pain/illness, or 24/48-hour observation cannot be silently marked GREEN.
8. Write the retro to `record/plan-execution/week-<start>-<end>-execution.md` (same date slug as the plan file) using the template below.
9. Backfill the plan file's post-execution review checklist: `[x]` answered with data inline, `[~]` partially answerable, `[ ]` awaiting user input — mirror what the existing weeks look like.
10. End with the carry-forward block, then offer to run `weekly-plan-gen` for next week.

## Completion States (per-day judgment)

| State | Meaning |
|---|---|
| ✅ done-as-planned | Done as planned (volume AND intensity discipline) |
| ✅/❌ done-with-named-deviation | Done but with a named deviation (e.g. volume met / HR drifted to Z3) — name the axis |
| ⚠️ deliberate-adjustment | Deliberately skipped or adjusted for a stated reason (red gate, niggle) — counts as a GOOD decision, not a failure |
| ❌ passive miss | No decision was made; the session just didn't happen |
| 🔁 moved | Moved/swapped within the week — note where it landed and what it displaced |

deliberate-adjustment vs passive miss is the load-bearing distinction: grade the week's decision quality, not just its completion percentage.

## Output Template (house format)

Section headings render in the athlete's OUTPUT language at generation time.

```
# Week N Execution Retro · M/D – M/D (theme)
> retro date / data sources / corresponding plan
## TL;DR                        ← one verdict sentence + 3 key numbers + top deviations
## 1. Per-day completion table  ← Day | Planned | Actual | State
## 2. Quality-session deep dive ← per quality session + LSD, tables vs prior week & vs plan
## 3. Recovery / sleep          ← Recovery/HRV/RHR trajectory · overtraining check (incl. monotony) · sleep
## 4. Highlights / fixes        ← ✅ list / ⚠️ list
## 5. Checklist backfill        ← the plan's review checklist, backfilled line by line
## 6. Carry-forward to Week N+1 ← carry-forward (below)
## Data caveats                 ← data caveats/outages, if any
```

Carry-forward block must contain: the active validated pace prescription for each relevant domain/surface plus any provisional validation action (from `athlete/pace-state.json`), gate/recovery status (any amber/red pattern), niggle status, weekly volume landed + recommended next step, discipline items to carry (e.g. Z2 cap), and any user decisions needed for next week. If the retro observed a new max HR, update `athlete/profile.md` in the same session using the re-baseline propagation in `training-analysis/references/heart-rate-zones.md`. Pace decisions update `athlete/pace-state.json`; the profile may display a dated snapshot but is not the pace source of truth.

## Quirk accrual

**Quirk accrual:** when analysis reveals a reproducible personal pattern — a route quirk, device limitation, schedule reality, or account-level data gap — propose recording it in `athlete/quirks.md` (date, pattern, evidence, how to apply), get the user's confirmation, then append it. Read quirks before every analysis.

## Guardrails

- Never invent RPE, weight, or subjective states — ask, or mark pending like the existing retro precedent does.
- If RPE is missing, compute monotony/strain provisionally with an HR-based unit and label the result pending / lower-bound — HR under-counts strength days, which biases monotony DOWN and can mask a red flag.
- Label every 80/20 number with its caliber; whole-run average HR is not zone evidence.
- A week without one true rest day, or monotony >~2.0 at high load, must be flagged in the overtraining check even if HRV looks fine.
- Trim planned pauses recorded in `athlete/quirks.md` before EF/decoupling; verify rep counts from HR streams, not laps.
- If a selected provider or capability is missing/broken, follow the `data-access` and `training-analysis/references/data-sources.md` playbooks and document it in the data-caveats section. Never silently switch to another enabled activity provider.
- Scheduling-preference deviations (a same-day run+strength, an off-default two-a-day) are plan-default mismatches, not execution failures, and not ✅/❌ named deviations — they are the athlete's prerogative when capacity allowed. Grade them neutrally (use 🔁 only if a session actually moved); surface only a genuine load/recovery consequence, never the schedule-preference mismatch itself.
- A completed session is not automatically calibration-GREEN. GREEN additionally requires same-domain/surface comparability, intended RPE, stable form/pacing, no pain/illness, and normal 24-hour and 48-hour observations as defined by `recalibrate-running-paces`.
