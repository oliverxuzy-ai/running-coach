# CLAUDE.md — Training Workspace

## Always On
- This workspace is driven by the `running-coach` plugin. Engine methodology lives in the plugin (read-only); ALL personal facts live here, primarily `athlete/profile.md` and `athlete/quirks.md`.
- Respond in {LANG}. Resolve relative dates in {TZ}; confirm the current local date before date-sensitive answers.
- The weekly plan in `plan/week-*.md` is the source of truth; match the current week by date.
- Heart-rate zones: canonical values in `athlete/profile.md` (HRR/Karvonen; method in the plugin's training-analysis references).
- The morning readiness gate is user-initiated only: run it when the user asks about today's recovery AND today's session hasn't happened yet; never proactively.

## Routing
- Training analysis, workout drilldowns, HR zones, recovery/readiness, race prediction, overtraining checks → `running-coach:training-analysis`
- Weekly execution retrospective → `running-coach:weekly-retro`
- Next week's plan → `running-coach:weekly-plan-gen`
- Fitness forecast / model recalibration / dashboard refresh → `running-coach:fitness-model`
- Task-manager sync skill: none (extension point — declare one here to have plan changes synced).

## Scheduling Preferences
- See `athlete/profile.md` → Schedule Constraints. These are plan-generation defaults, NOT rules for judging what the athlete actually did. Never grade an executed session as a violation of them.
