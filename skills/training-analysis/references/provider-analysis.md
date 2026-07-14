# Provider-Specific Run Analysis

The shared report and scenario checklist apply to both providers. After those are selected, automatically follow the route matching `routing.activity_primary`. Never query the other enabled provider to enrich or replace the selected primary.

## Garmin Primary

Use Garmin summary, splits, and original-FIT records only when their capabilities are verified for the activity.

Prioritize Garmin's richer available evidence:

- Summary and splits: training effect, RPE, HR, pace, elevation, power, cadence, and other returned fields.
- Original FIT: high-resolution HR, speed, power, cadence, altitude, grade, temperature, and location.
- Running dynamics such as ground-contact time, vertical oscillation, vertical ratio, and stride length only when actually returned and provenance is clear. Their absence is normal; omit the subsection cleanly.

For biomechanics:

- Report actual values and within-run trends at matched pace, grade, and surface.
- Prefer the athlete's own comparable-run baseline over universal cadence, GCT, or vertical-ratio targets.
- Late cadence decline, longer contact time, or rising vertical ratio may support a fatigue hypothesis only when pace/grade and the measurement method are comparable.
- Never infer injury risk from one GCT, cadence, oscillation, or vertical-ratio value.

For power:

- Report average and segment power when verified. Report normalized power only when Garmin supplies a clearly defined value; do not invent or cross-provider derive it.
- W/kg needs a current, user-approved body weight. Do not fetch or persist profile weight solely for this calculation.
- Interpret pace-versus-power changes only after checking grade, wind, stops, and sensor/algorithm consistency.

Garmin Training Effect, Body Battery, Training Readiness, and ACWR may be reported as device context, but they cannot override the plan comparison, raw HR/RHR/HRV/sleep evidence, or the repository's load guardrails.

## Strava Primary

Use Strava summary, laps, and streams only when their capabilities are verified for the activity.

When a verified high-resolution pace stream exists, add micro-pacing analysis to the relevant steady segment or work reps:

- Exclude warmup, cooldown, recoveries, pauses, the first 30 seconds of a continuous run, and obvious GPS spikes.
- `CV = population_stddev(speed) / mean(speed) × 100%`.
- Compute CV per homogeneous segment. Never combine interval work and recovery into a whole-activity CV.
- Interpret `<5%` as very stable and `>10%` as high variability only for flat or grade-controlled uninterrupted segments. Hills, turns, congestion, and tactical surges can make the thresholds inapplicable.
- CV describes speed variability; it does not by itself prove glycogen economy or metabolic cost.

If the pace stream is unavailable, use selected-primary laps as a coarse proxy:

- Report fastest versus slowest comparable lap and percent spread using speed, not signed pace subtraction.
- Do not compare warmup, recovery, cooldown, or unequal-purpose laps.
- State that within-lap surges, brief stops, and rep overshoot could not be measured.

With location/pace streams, count material near-zero-speed events only after distinguishing planned recovery, traffic stops, and GPS dropout. Do not assign a generic energy penalty to every stop.

Strava cadence and power are optional per-account and per-activity evidence. Use them when verified, but do not promise Garmin-only running dynamics.
