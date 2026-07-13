---
name: weekly-plan-gen
description: Use when the user asks to generate or draft next week's training plan (plan next week, write the Week N plan, draft the next block), after a weekly retro, or when the upcoming week has no plan/week-*.md yet.
---

# Weekly Plan Generation

Generate the next `plan/week-*.md` in the house template from the latest retro. Follow `references/training-rules.md` for all load numbers and scheduling rules — this skill describes the procedure, the rules file owns the values.

## Inputs (read all before drafting)

1. Read `athlete/profile.md`, `athlete/quirks.md`, and `athlete/data-sources.json` first. If the profile exists but `data-sources.json` does not, invoke `coach-init` in infra migration mode to add provider state without changing the profile or coaching values, then resume. Take language and timezone from the profile; read its Schedule Constraints, Injury & Safety Caps, Current Capacity, and Goals. Resolve dates in the profile's timezone; produce user-facing output in the profile's language.
2. Latest retro in `record/plan-execution/` and the outgoing plan's post-execution review checklist — especially the carry-forward block and the CURRENT threshold pace anchor (never a remembered one).
3. Recovery trend: the selected recovery primary's continuous RHR/HRV series vs its own baseline, plus `record/niggle-log.md`. Do not splice Garmin and WHOOP days.
4. Position in the cycle: which week number, and whether a deload is due (declared in prior plan headers, e.g. "next week = Week 8 deload" — honor such declarations).
5. Calendar: the upcoming test/race (the profile's target race). If it is ≤~2 weeks away, generate the taper/test week per `training-analysis/references/race-prediction.md` instead of a normal week.

## Open Decisions First

Before writing, surface the genuinely open user choices (the house plans record these as "user decisions"): e.g. LSD length vs an active injury cap, strength emphasis (upper-only vs reintroducing legs), quality-session type when the retro allows alternatives, total volume when recovery is ambiguous. Ask, get answers, then write — do not silently decide for the user.

When a previously declared number (e.g. a deload target written weeks ago) conflicts with the rule applied to what actually happened (e.g. −25-30% off the real landed volume), present both numbers and let the user pick — don't silently copy the stale declaration or silently override it.

## Doctrine (encode into every draft; values in `references/training-rules.md`)

- Scheduling: the athlete's plan-default preferences live in `athlete/profile.md` → Schedule Constraints (generation-only; NEVER a yardstick for executed training). If the user requests a conflicting layout, flag it before writing.
- ONE quality session per normal week. A second hard touch only in a sanctioned peak/sharpening week, on a legal two-a-day (per Schedule Constraints). Do not add intensity to chase progress — that is the classic amateur error.
- Intensity distribution and phase logic (75/25–85/15 band, pyramidal base → polarize the final ~4-6 weeks, VO2max block length/spacing): `references/training-rules.md`. Prescribe VO2max reps (default 4×4 min or 5×3 min) by breathing/RPE 9-10 and late-rep HR ramp — NOT by touching max HR.
- Easy/LSD Z2 discipline is rule #1: hard cap per the current zone table (`training-analysis/references/heart-rate-zones.md`); grey-zone drift is the named enemy.
- Volume is the primary long-term lever (added as easy km, not intensity); weekly step per the rules file; respect declared caps — never add mid-week volume because the athlete feels good.
- Honor every active cap in `athlete/profile.md` → Injury & Safety Caps until a retro explicitly clears it (mechanism in `references/training-rules.md`).
- Strength: place per Schedule Constraints. If/when heavy lower-body work is reintroduced (economy lever, ≤4-6RM), schedule it run-first-then-legs, never the day before the LSD, with an easy/rest day after (safety sequencing in the rules file).
- Keep ≥1 true rest day (monotony control, `training-analysis/references/training-load.md`).
- Hot-weather LSD timing is flexible and sleep-first where sleep is the athlete's binding constraint (`athlete/quirks.md`); pace targets are maps, HR/breathing is the compass; add the fueling line when the LSD ≥~90 min (`training-analysis/references/fueling.md`).
- Morning-gate table: reference the canonical gate (`training-analysis/references/overtraining.md`) and print the current absolute equivalents, computed from the profile baseline and stating the baseline they assume.

## House Template

Section headings render in the athlete's OUTPUT language at generation time.

```
# Week N Plan · M/D – M/D (phase · theme)
> intro block: last week's conclusion → this week's theme; weekly volume (vs last week, % step); key user decisions;
> one HR-caliber line (HRR method + pointer to heart-rate-zones.md); macro-plan deviation note (if any)
## Design Logic (from the Week N-1 retro + user choices)   ← table: what last week taught / what the user chose → this week's action
## Day-by-Day Schedule                                     ← table: Day | Session | Pace | HR target | Notes; weekly-total row
## Quality Session Detail                                  ← structured code block + per-rep pace/HR/RPE table + execution cues
## Three Key Disciplines                                   ← this week's top-3 priorities, drawn from last week's misses
## Morning Readiness Gate                                  ← caliber pointer to overtraining.md + current absolute-equivalents table (state the baseline)
## Post-Execution Review Checklist                         ← checkbox list customized to this week's calibration questions
```

## First Week (right after coach-init, no retro yet)

When invoked right after coach-init (no retro exists), build Week 1 from the profile's Current Capacity conservatively: volume = observed current weekly volume (no step-up); LSD ≤ recent longest +10%; quality only with demonstrated intensity tolerance; beginners start Z2-only. Still honor every active Injury & Safety Cap and Schedule Constraint, and surface Open Decisions First as usual.

## After Writing

1. Sanity-check the draft against every constraint above and in `references/training-rules.md` (day assignments, totals math, gate numbers vs current baseline, active caps).
2. **After writing (extension point):** if the active workspace instruction file (`CLAUDE.md` or `AGENTS.md`) declares a task-manager sync skill, invoke it now; v1 ships none — the plan file is the only source of truth.
3. Report what was created, the volume step, and any assumptions the user should confirm.
