# Training Plan Rules

Load numbers, scheduling, deload cadence, and progression rails for weekly plan generation. This file owns the doctrine and the values; the athlete's own preferences and current caps live in `athlete/profile.md`. When a plan document and this file disagree on a number, this file wins.

## Source Of Truth

- Weekly plans live in `plan/week-<start>-<end>.md` (no phase suffix — the phase varies per athlete and is stated in the plan title, not the filename).
- Match the active week by date before reading or changing a plan.
- The plan file is the single source of truth for the week's training.
- `athlete/pace-state.json` is the canonical location for numerical hard-session prescriptions. Match domain and surface, use only the active validated prescription for ordinary planning, and treat profile/plan/retro values as dated display snapshots or evidence.
- A provisional pace candidate never replaces the active validated prescription. It may appear only in its named validation session with every non-pace load axis held stable; if no active validated prescription exists, use an allowed RPE/form fallback.

## Scheduling Constraints

- The athlete's plan-default scheduling preferences (available days, long-run day, two-a-day preference, strength placement) live in `athlete/profile.md` → Schedule Constraints. They govern plan GENERATION only — NEVER grade executed training against them. Do not restate divergent copies; reference the profile.
- Two-a-day sequencing: quality run first, strength after.
- Heavy lower-body strength (when reintroduced) sits on a quality-run day (run first) or a standalone strength day — never the day before the long run, and with an easy or rest day the day after.

## Load And Progression

- One quality session per normal week; a second hard touch only in a sanctioned peak week on a legal two-a-day.
- Weekly running volume step ≤~10% (deliberate +5-8% steps are the norm, not under-shooting). Respect any declared volume cap in the plan header ("this far and no further") — no mid-week additions because the athlete feels good.
- Deload week every ~4 weeks, volume down 25-30%. Honor deload declarations made in prior plan headers.
- A deload week keeps at most one LIGHT quality touch (e.g. a short threshold segment at the current anchor pace) — never a new stimulus type; pure-Z2 deloads are also fine.
- Volume is the primary long-term lever (toward the athlete's Goals-defined volume target over quarters, added as easy km); intensity is secondary.
- Keep easy and LSD work truly Z2 (cap per `training-analysis/references/heart-rate-zones.md`) — grey-zone drift is the #1 named failure.
- Keep at least one true rest day per week (monotony control; see `training-analysis/references/training-load.md`).
- Count strength in total load (sRPE), especially during beginner endurance blocks.
- ACWR 0.8-1.3 is descriptive context only, not a validated injury predictor — the operative rails are the volume step, deload cadence, monotony, and the recovery gate.

## Intensity Distribution

Intensity distribution: 75/25–85/15 time-in-zone is the acceptable band; base/build weeks lean pyramidal (threshold quality), the last ~4-6 weeks before a goal test polarize (VO2max long intervals 4×4 / 5×3 min; blocks ≤4-6 weeks, ~8-12 weeks apart).

## Injury & Safety Caps

- Honor every active cap in `athlete/profile.md` → Injury & Safety Caps until a retro explicitly clears it (record the clearance in the retro AND update the profile). Examples: a long-run distance ceiling, "no VO2max until cleared", a surface or session-type restriction. A cap is a hard limit on generation, not an open decision — it is lifted only by an explicit retro clearance, never by the athlete feeling good on the day.

## Readiness Gate

- The canonical morning gate lives in `training-analysis/references/overtraining.md` (relative-to-baseline). Weekly-plan gate tables reference it and may print current absolute equivalents, stating the baseline they assume (propagation rule in `heart-rate-zones.md`).

## After Plan Changes

- If a weekly plan is created, moved, downgraded, or edited, and the active workspace instruction file (`CLAUDE.md` or `AGENTS.md`) declares a task-manager sync skill, invoke it (upsert semantics — it reconciles, so re-runs are safe). v1 ships none — the plan file is the only source of truth.
- Generate new weeks with the `weekly-plan-gen` skill from the latest `weekly-retro` output.
- Sync is agent behavior, not a file watcher; manual edits by the user do not automatically propagate.
