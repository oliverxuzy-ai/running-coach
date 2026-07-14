# Reporting Standards

Use this shared report contract for every completed-run analysis, regardless of whether Garmin or Strava is the selected activity primary. Keep the report proportional to the workout: omit unavailable optional sections cleanly instead of printing empty headings.

## Evidence Rules

- Every quality judgment cites actual values. Do not write vague claims such as "pace was consistent" without the relevant pace range, split, CV, HR, power, or duration.
- Compare the execution with the planned intent first. When no matching plan exists, label the workout type as inferred rather than known.
- Separate warmup, main set, recoveries, cooldown, pauses, and unrelated segments before computing quality metrics.
- Use only verified fields from the selected activity primary. State the provider, what was checked, any fallback used, and what remains uncertain.
- Missing data lowers confidence; it does not lower the workout rating. Never invent a red flag to fill the template.

## Shared Report Shape

1. **Training context and intent** — actual start time, indoor/outdoor, planned or inferred workout type, distance/duration, environment when relevant, and the session's intended stimulus.
2. **Execution table** — for workouts with laps or reps, list each meaningful segment's pace, HR, power when available, and whether it met intent. Do not treat recovery segments as failed hard reps.
3. **Physiological execution** — report the relevant HR-zone control, drift, threshold dwell, EF/decoupling, or recovery behavior selected by the scenario checklist.
4. **Provider-specific evidence** — add Garmin mechanics/power or Strava micro-pacing only through `provider-analysis.md` and only when required capabilities are verified.
5. **Load and recovery context** — include only when it changes interpretation or the user asks for it. Load computations live in `training-load.md`; do not reproduce their formulas here.

For cross-run comparisons, report each run's start time, location, and hourly weather window (apparent temperature, humidity, wind), estimate how much weather plausibly explains, and note heat-acclimation state when runs are weeks apart.

## Coach Summary

Always end the report with this section, even when data is incomplete:

- **Overall assessment**: `S / A / B / C / D`, plus a one-sentence rationale and confidence (`high / medium / low`). Grade execution against intent, not raw speed or fitness. Do not assign `S` when decisive evidence is missing; do not reduce a grade merely because optional metrics are unavailable.
- **✨ Highlights**: 2–3 genuinely strong findings with exact numbers. If fewer than two are supported, report only those supported.
- **⚠️ Red flags**: 0–3 actionable concerns with exact numbers and likely consequence. Say "No data-supported red flags" when none exist.
- **🎯 Next step**: 1–2 concrete recommendations for the next relevant session, grounded in today's evidence and the active plan. Do not casually rewrite the weekly plan from one noisy metric.
- **Data limits**: one concise line naming missing evidence or fallbacks when confidence is not high.

Rating guide:

- `S`: intended stimulus executed exceptionally with strong control and no material issue.
- `A`: intent achieved with only minor, non-limiting gaps.
- `B`: useful session, but one or more execution issues reduced the stimulus or raised its cost.
- `C`: material deviation, fade, or intensity-control problem substantially compromised intent.
- `D`: session was counterproductive or continuing created a clear safety concern.
