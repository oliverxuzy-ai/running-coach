# Training Workspace Instructions

## Always On

- This workspace is driven by the `running-coach` plugin. Engine methodology lives in the plugin (read-only); ALL personal facts live here, primarily `athlete/profile.md`, `athlete/quirks.md`, `athlete/data-sources.json`, and `athlete/pace-state.json`.
- Respond in {LANG}. Resolve relative dates in {TZ}; confirm the current local date before date-sensitive answers.
- Read and validate `athlete/data-sources.json` before live data access. Use only providers in `routing.enabled_providers` with healthy/verified capabilities; a globally registered MCP is not workspace consent. Fetch and normalize live activities only from the explicit Garmin-or-Strava `routing.activity_primary`; never union or silently fail over to another enabled provider. Validate every later candidate state against the prior file; authorize a primary-change flag only after the user's explicit choice.
- The weekly plan in `plan/week-*.md` is the source of truth; match the current week by date.
- Heart-rate zones: canonical values in `athlete/profile.md` (HRR/Karvonen; method in the plugin's training-analysis references).
- The morning readiness gate is user-initiated only: run it when the user asks about today's recovery AND today's session hasn't happened yet; never proactively.

## Routing

- Provider discovery, single-primary Garmin/Strava activity access, Garmin/WHOOP recovery access, normalization, and provenance → `running-coach:data-access`
- Training analysis, workout drilldowns, HR zones, recovery/readiness, race prediction, overtraining checks → `running-coach:training-analysis`
- Weekly execution retrospective → `running-coach:weekly-retro`
- Next week's plan → `running-coach:weekly-plan-gen`
- One-time, self-contained Week 1-12 program from the workout library (explicit user request + extra inputs; independent of weekly rolling) → `running-coach:generate-running-plan`
- Same-domain/surface hard-session pace review, provisional validation, activation, or rollback → `running-coach:recalibrate-running-paces`
- Fitness forecast / model recalibration / dashboard refresh → `running-coach:fitness-model`
- Task-manager sync skill: none (extension point — declare one here to have plan changes synced).

## Scheduling Preferences

- See `athlete/profile.md` → Schedule Constraints. These are plan-generation defaults, NOT rules for judging what the athlete actually did. Never grade an executed session as a violation of them.
