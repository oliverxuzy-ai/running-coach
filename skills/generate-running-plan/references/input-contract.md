# Input contract

Use this contract only after the user explicitly requests one complete Week 1–12 plan. Existing running-coach workspace data may prefill factual history, but do not run the generator until the user confirms the plan-specific choices below.

Keep all runtime athlete data in the conversation or a temporary working location outside the entire running-coach plugin repository. Never write athlete inputs into the plugin.

## Explicit plan request and confirmations

Require this block. Do not synthesize either confirmation flag from an existing profile.

```yaml
planning_preferences:
  full_12_week_plan_requested: true
  primary_goal: non-empty string
  plan_start_date: YYYY-MM-DD
  schedule_mode: role_based | weekday_scheduled
  load_constraints_confirmed: true
  recent_quality_history_confirmed: true
```

- `full_12_week_plan_requested` distinguishes this skill from next-week generation.
- `load_constraints_confirmed` means the user has reviewed the stable target, frequency, session caps, hard-session request, and effort setting for this specific plan.
- `recent_quality_history_confirmed` means `hard_history` is either the user's confirmed recent comparable history or an intentionally empty list. Do not silently treat unavailable history as confirmed zero history.
- `role_based` produces ordered weekly roles without fixed weekdays. `weekday_scheduled` requires enough runnable days to place all sessions with legal quality spacing.

## Load and recent-training inputs

Require all fields:

```yaml
stable_weekly_distance: number
unit: km | mile
desired_runs_per_week: integer
current_runs_per_week: integer

session_caps:
  conversational_run: number
  long_run: number
  hard_session: number

requested_hard_sessions_per_week: integer
effort: easy | medium | hard

recent_training:
  last_4_weeks_distance: [number, number, number, number]
  last_4_weeks_hard_sessions: [0..2, 0..2, 0..2, 0..2]
  longest_single_run_last_30_days: number
  continuous_running_weeks: integer
  recent_hard_sessions_per_week: 0 | 1 | 2
```

Treat `recent_hard_sessions_per_week` as the runner's current normal pattern and use `last_4_weeks_hard_sessions` to verify that it was sustained. Permit two planned hard sessions only when all four recent weeks support two; otherwise cap the plan at one.

Do not generate a numerical 12-week hard plan without four weekly distance values and L30. Route insufficient running history or return-from-injury cases to a base/return-to-run workflow.

## Schedule and race intent

Require both objects, including an explicit no-race choice.

```yaml
availability:
  preferred_long_run_day: monday | tuesday | wednesday | thursday | friday | saturday | sunday | null
  runnable_days: [weekday, ...] | null

race:
  exists: boolean
  distance_km: number | null
  date: YYYY-MM-DD | null
  plan_week: 1..12 | null
```

For `weekday_scheduled`, require `runnable_days` to contain at least `desired_runs_per_week` unique days and require any preferred long-run day to appear in that list. For `role_based`, the user may explicitly confirm both availability fields as `null`.

When `race.exists` is true, require the race distance and either its date or its mapped plan week. If both are present, they must map consistently from `plan_start_date`. Never add a taper when `race.exists` is false. Default a race to Week 12 only when the user explicitly wants the plan to culminate in that race and confirms that mapping.

## Pace anchors

Require an explicit anchor confirmation, even when every numeric anchor is unavailable:

When prefilling from an existing athlete workspace, accept a numeric hard-session anchor only from `athlete/pace-state.json` when its prescription is `active validated` and its `domain + surface` matches the planned workout. Do not prefill from profile or retro snapshots, and do not promote a provisional candidate into an ordinary 12-week prescription. The user must still confirm every accepted prefill.

```yaml
paces:
  anchors_confirmed: true
  pace_3k: "MM:SS/km" | "MM:SS/mile" | null
  pace_5k: "MM:SS/km" | "MM:SS/mile" | null
  pace_10k: "MM:SS/km" | "MM:SS/mile" | null
  pace_lt: "MM:SS/km" | "MM:SS/mile" | null
  pace_hm: "MM:SS/km" | "MM:SS/mile" | null
  source_dates:
    pace_3k: date | null
    pace_5k: date | null
    pace_10k: date | null
    pace_lt: date | null
    pace_hm: date | null
  source_methods:
    pace_3k: race | standardized_tt | repeated_training | device | null
    pace_5k: race | standardized_tt | repeated_training | device | null
    pace_10k: race | standardized_tt | repeated_training | estimate | null
    pace_lt: lab | standardized_30min_tt | repeated_training | device | null
    pace_hm: race | repeated_race_pace_blocks | estimate | null
```

Do not require or derive a numerical easy pace. Prescribe every easy, recovery-running, warm-up, cool-down, and ordinary long-run segment as **conversational pace**: full sentences, controlled breathing, CR10 RPE 2–4.

If a hard workout lacks a reliable same-domain anchor, use a catalog-approved RPE/form fallback or choose another workout. Do not invent a pace from a goal time.

## Confirmed comparable hard-session history

Include the user's confirmed list; use an empty list only after explicit confirmation that no usable records are available:

```yaml
hard_history:
  - dose_family: short_repetition | long_interval | mixed_interval | continuous_threshold | threshold_repetition | pace_10k | pace_hm
    work_minutes: number
    total_distance: number
    completed: boolean
    session_rpe_cr10: number
    recovered_within_48h: boolean
```

Record `total_distance` in the selected plan unit. Prefer the most recent two to four comparable successful sessions. Omit an uncertain entry rather than inventing work minutes or recovery status. With no usable history, begin at the lower edge of the novel dose range and exclude advanced/high-volume templates.

## Readiness confirmation

Require the user to answer every field for the current planning decision:

```yaml
readiness:
  answers_confirmed: true
  current_pain_changes_gait: boolean
  returning_from_injury: boolean
  current_systemic_illness: boolean
  chest_pain: boolean
  fainting: boolean
  unusual_breathlessness: boolean
  historical_injury_without_current_symptoms: boolean
```

- Gait-changing pain, systemic illness, chest pain, fainting, or unusual breathlessness: do not generate hard sessions.
- Returning from injury or nearly no running in the previous two weeks: stop and route to a separate return-to-run plan.
- Historical injury without current symptoms: allow the plan, but cap the first block at one hard session per week and exclude structured long runs.
