# Planning rules

## Contents

1. Terms and constants
2. Hard-session count
3. Twelve-week distance skeleton
4. Weekly intensity budget
5. Hard-session dose
6. Long run
7. Structured long run
8. Workout selection and scaling
9. Role scheduling
10. Race taper
11. Static execution fallbacks
12. Required audits

## 1. Terms and constants

```text
B = average of the last four representative training weeks
L30 = longest single run in the prior 30 days
S = stable weekly distance target

weekly_ceiling = S * multiplier
multiplier = {easy: 1.00, medium: 1.10, hard: 1.20}
```

The weekly ceiling permits template closure; it is not a target that must be reached. Reach the stable target first and use additional space only in suitable build/peak weeks.

Use kilometers internally and convert at input/output boundaries. Round session distances only after closure; redistribute rounding differences to conversational mileage, never to quality work.

Call all easy running **conversational pace**. Internal `low` means clearly conversational, not a numerical pace.

## 2. Hard-session count

```text
structural_cap = min(2, max(0, desired_runs_per_week - 2))
if effort == easy:
    structural_cap = min(structural_cap, 1)

history_cap =
    0 if returning from injury, insufficient base, or readiness red
    2 if the runner tolerated two hard sessions/week for at least four recent weeks
    1 otherwise

hard_count = min(requested_hard_count, structural_cap, history_cap)
```

Defaults:

- Two runs/week: no hard session.
- Three runs/week: at most one.
- Four runs/week: one unless recent history supports two.
- Five or more runs/week: at most two.
- Easy plan difficulty: at most one scaled standard hard session.
- A time trial or all-out B-race consumes one hard-session slot.

These are conservative product rules. If the requested count is infeasible, lower it explicitly and explain why.

## 3. Twelve-week distance skeleton

### No race

```text
Weeks 1–3: build
Week 4: deload
Weeks 5–7: build
Week 8: deload
Weeks 9–11: build
Week 12: deload, optional non-maximal assessment
```

### Build distance

```text
W1 <= min(weekly_ceiling, B * 1.10, session_capacity)

if adding a run day or increasing hard_count:
    W1 <= min(weekly_ceiling, B, session_capacity)

later_build <= min(
    weekly_ceiling,
    previous_comparable_build_anchor * 1.10,
    session_capacity
)
```

Use a deterministic default progression of 5% when progression is allowed. Do not increase merely because a new week began.

### Deload

```text
deload_distance = prior_block_peak * 0.65
deload_quality_work = prior_comparable_work * 0.60
first_week_after_deload <= prior_block_peak
```

Reduce the long run about 20–35%, reduce quality work about 30–50%, and remove or convert a hard session when needed. Exclude structured long runs, time trials, and race practice.

Interpret the 10% rule between comparable build anchors. Returning from a planned deload to the previous peak is a structural exception, not a new high. Never create a new high immediately after deload.

If the stable target is unreachable within the constraints, return the safe attainable plateau and recommend a longer build instead of breaking a cap.

### Future-week assumptions

Define every session in all twelve weeks at generation time. Weeks 2–12 may assume normal recovery only within current demonstrated tolerance; this assumption must not defer workout selection or leave a catalog slot unresolved.

Attach a normal-recovery continuation condition and a concrete Amber fallback to each future week. These are execution branches inside the original static plan, not instructions to recalculate or roll the plan forward.

## 4. Weekly intensity budget

Prefer time by intensity:

```text
non_low_ratio = (moderate_minutes + high_minutes) / total_running_minutes
```

Product caps:

| Effort | Non-low cap |
|:---|---:|
| easy | 15% |
| medium | 20% |
| hard | normally 25%; absolute maximum 30% |

Classify conversational warm-up, cool-down, recovery runs, and ordinary long runs as low. Count controlled steady/float work as moderate when it is no longer fully conversational. Count race-pace, threshold, interval, and TT work in moderate/high as appropriate.

Use two passes:

1. Estimate conversational minutes from recent actual duration and place preliminary long/hard candidates.
2. Resolve segment paces, recompute exact candidate minutes, then scale quality work until the cap passes.

If actual duration history is missing, use quality distance as a labeled proxy; do not claim an exact time-distribution audit.

## 5. Hard-session dose

### Experience level

- Novel/returning: no comparable session in the prior six weeks or less than roughly eight continuous running weeks.
- Adapted: at least four comparable successful sessions in the prior six to eight weeks with expected RPE and normal 24–48 hour recovery.
- Advanced-history: at least eight to twelve weeks of stable quality training and direct history in the same family.

These are product qualification rules, not physiological categories.

### Work-minute ranges

Assign one dose family. Explicit race pace and threshold purpose take priority over rep-distance classification.

| Dose family | Novel | Adapted | Advanced-history |
|:---|---:|---:|---:|
| short_repetition: usually <2-minute reps faster than current 5K | 6–10 | 10–15 | 12–20 |
| long_interval: usually 2–5-minute reps around current 3K–5K intensity | 8–12 | 12–18 | 15–25 |
| continuous_threshold | 12–20 | 20–30 | 25–40 |
| threshold_repetition | 15–25 | 25–35 | 30–45 |
| pace_10k | 12–20 | 20–30 | 25–35 |
| pace_hm | 15–25 | 25–40 | 35–50 |
| 5K time trial | fixed 5K assessment | fixed 5K assessment | fixed 5K assessment |

For `mixed_interval`, calculate each component and apply the most restrictive applicable short/long-interval cap to the combined quality work. Do not add both family allowances together.

### Target and cap

```text
H_type = median work minutes of the last 2–4 comparable successful sessions

T_reference =
    family lower bound, when no comparable history exists
    clamp(H_type, family lower bound, family upper bound), otherwise

T_requested =
    0.40–0.60 * last familiar race-relevant work in taper
    0.50–0.70 * pre-deload work in deload
    pre-deload work in the first week after deload
    1.05 * T_reference only when readiness is green and no other load axis progresses
    0.80–0.90 * T_reference when readiness is amber
    no hard session when readiness is red
    T_reference otherwise

T_cap = min(
    family upper bound,
    H_type * 1.10 when history exists,
    remaining weekly non-low budget
)

T_target = min(T_requested, T_cap)
```

For fixed repetitions, choose the integer structure nearest `T_target` without exceeding `T_cap`. If no viable repeat count exists, use a shorter rep/time-based variant or another workout family.

Compute total session distance:

```text
D_total = warmup + work + running_recoveries + cooldown

D_total <= min(
    user session cap,
    1.10 * L30,
    1.10 * recent comparable total distance when available,
    remaining weekly distance
)
```

Do not shorten warm-up below a sensible progression merely to fit a cap; choose a smaller session.

### One load axis

Advance only one:

- Intensity: pace or harder domain.
- Quality volume: work minutes, work distance, repetitions, or blocks.
- Density: shorter or more active recovery.
- Weekly exposure: total weekly distance or frequency.

Fields inside one axis may change together; do not count repetitions and work minutes as separate axes.

## 6. Long run

```text
long_run <= min(
    user long-run cap,
    1.10 * L30,
    remaining weekly capacity
)
```

Use roughly 25–35% of weekly distance as a selection preference for runners with five or more runs/week, not as an injury threshold. Allow a higher share at lower frequency only with historical tolerance and all session caps passing.

Run an ordinary long run at conversational pace. Do not turn it into threshold work to close weekly mileage.

## 7. Structured long run

Allow only when all are true:

```text
effort == hard
desired_runs_per_week >= 5
recent history supports 2 hard sessions/week
phase is build or race-specific
no pain, illness, or recovery flag
weekly non-low budget passes
```

Rules:

- At most once per three-week build block and never in consecutive weeks.
- Treat it as a third quality stimulus even though it does not consume the user's ordinary hard-session quota.
- Do not also increase weekly distance or another quality axis that week.
- Reduce one ordinary hard session's work by about 20–30%.
- First exposure: 15–20% of long-run time faster than conversational.
- Adapted: 20–35%; advanced hard plan usually no more than 40%.
- Reserve up to 50% only for a race-specific peak with direct comparable history.
- Keep most faster work from steady to current HM pace; LT-or-faster work normally no more than 10–15% of the full run.
- Do not add structured fast work in the same week that long-run distance materially increases.

## 8. Workout selection and scaling

Filter `workout-catalog.json` in this order:

1. Selectable and correct role.
2. Phase fit.
3. Effort fit. For easy effort, permit only `standard` templates containing medium in `effort_fit`, scaled to the low dose and 15% cap; exclude advanced, high-volume, hard-only, TT, and structured long runs.
4. Required numeric anchors available, or an explicit RPE fallback is acceptable.
5. Dose family and expected rep duration fit the intended stimulus.
6. Work target/cap, weekly non-low budget, user session cap, and L30 gate pass.
7. Prefer the closest structure to the target without exceeding its cap, then prefer phase fit, lower difficulty, and recent variety.

Scale in this order:

1. Reduce complete repetitions while preserving workout shape.
2. Reduce complete blocks or paired sets.
3. Shorten continuous tempo/structured blocks only when the workout's meaning remains intact.
4. Adjust conversational auxiliary mileage after preserving a sensible warm-up/cool-down.
5. Choose another template if scaling breaks the workout's meaning.

Recalculate total, structured, and quality distance after every scale.

## 9. Role scheduling

Create weekly roles before dates. When dates are available:

- Never put ordinary hard sessions on adjacent days.
- Treat structured long runs as hard stimuli.
- Default to at least one non-quality day/about 48 hours between quality stimuli.
- Prefer longer spacing after very fast repetitions or a structured long run when recovery is incomplete.
- If availability cannot satisfy spacing, rearrange first, then downgrade a hard session to conversational; do not compress three stimuli.

The exact 48/72-hour language is a conservative scheduling default, not a universal recovery cutoff.

## 10. Race taper

No race date/goal means no taper.

Product windows:

| Race | Window |
|:---|:---|
| 5K/10K | 7–10 days |
| Half marathon | 10–14 days |
| Marathon | 14–21 days |

During taper:

- Reduce total pre-race training volume across the taper window around 41–60% from the recent peak. Use staged deterministic fractions of `50%` for a one-week taper, `65% → 50%` for two weeks, and `70% → 55% → 45%` for three weeks; these are product defaults, not universal physiology.
- Keep one short, familiar sharpening session; reduce reps/work minutes but retain current-ability pace.
- Add no new workout family, TT, structured long run, or missed-session makeup.
- Display formal race distance separately and exclude it from pre-race training-volume reduction math.

Taper replaces the ordinary build/deload phase; never stack two reductions.

## 11. Static execution fallbacks

Write the normal-recovery prescription and its fallback into the original Week 1–12 plan:

- Normal recovery: complete the already prescribed session only when the preceding comparable work landed at expected RPE, without abnormal pain or delayed recovery.
- Amber: use the prewritten 10–20% quality-work reduction or conversational replacement. Never make up missed distance later in the week.
- Red: skip hard work for worsening/gait-changing pain, systemic illness, chest pain, fainting, or unusual breathlessness and recommend appropriate evaluation.

Do not rewrite completed or future weeks in this skill. If the user later wants dynamic next-week planning, route that separate request to `weekly-plan-gen`; the standalone 12-week artifact remains unchanged unless the user explicitly requests a new full plan.

## 12. Required audits

Before delivery confirm:

```text
sum(session distances) == planned weekly distance
each session <= its user cap
each session <= 1.10 * rolling L30
new build peak <= 1.10 * previous comparable build peak
deload and post-deload rules pass
hard count and quality-stimulus count pass
non-low ratio/proxy passes
structured-long-run eligibility passes
quality-stimulus spacing passes when dates exist
taper exists only with a race and race distance is displayed separately
all required pace anchors are valid or numerical_target_unavailable is explicit
all twelve weeks contain resolved sessions plus any required fallback
```
