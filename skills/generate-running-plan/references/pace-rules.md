# Pace rules

## Contents

1. Core rule
2. Anchor validation
3. Pace codes
4. Workout classification
5. Execution overrides
6. Recalibration

## 1. Core rule

Use current ability to set pace and requested effort/history to set dose. Never make an easy plan by slowing all hard paces; reduce repetitions, work minutes, hard-session count, or structured-long-run frequency.

Call every easy segment **conversational pace**. Do not output an automatically calculated easy pace.

After selecting the correct current-ability domain, use `scripts/pace.py` for race-result pace conversion and repeat-split arithmetic. The script only converts units; it must never choose a domain or create a pace offset.

## 2. Anchor validation

Use same-domain evidence in this order:

1. Current standardized lab/field test or same-distance race/TT.
2. At least two comparable successful same-domain sessions.
3. Adjacent-distance estimate with an uncertainty label.
4. Device estimate as a candidate requiring confirmation.

For an existing running-coach athlete workspace, the only prefillable numeric prescription is the `active validated` value in `athlete/pace-state.json` whose `domain + surface` matches the workout. Profile/retro snapshots and provisional candidates are evidence for review, not ordinary-plan prescriptions. Require user confirmation even for a matching active value.

Goal time is never a current-fitness anchor.

Product freshness labels:

- High: no more than 8 weeks old in comparable conditions.
- Medium: 9–16 weeks old with continuous training and no material interruption.
- Stale: older than 16 weeks, or followed by injury, illness, or a long break.

Validate only numeric keys (`pace_3k`, `pace_5k`, `pace_10k`, `pace_lt`, `pace_hm`, optional critical speed). Treat `rpe`, talk test, and form quality as execution controls, not dated pace anchors.

## 3. Pace codes

Use direct same-domain anchors. Do not interpolate between one runner's 5K, threshold, and HM gaps with fixed fractions. When a same-domain anchor is unavailable, prefer RPE/form guidance or another workout over a fabricated exact pace.

| Code | Prescription | Control |
|:---|:---|:---|
| CONVERSATIONAL | No numeric formula | Full sentences, CR10 RPE 2–4 |
| RECOVERY | Conversational pace or slower | CR10 RPE 1–3 |
| FLOAT_ACTIVE_RECOVERY | No universal numeric formula | Controlled active recovery, RPE 3–4 |
| STEADY_LONG | No universal numeric formula | RPE 5–6; short phrases remain possible |
| HMP_CURRENT | Current validated HM pace | Current ability, not goal pace |
| ON_OFF_OFF | Current HM/controlled steady effort | Continuous paired workout |
| ON_OFF_ON | Current 5K-to-10K effort, chosen so the full pair stays controlled | Do not optimize the fast half alone |
| PROGRESSIVE_MID | Between conversational/steady and current HM effort | RPE about 6 overrides |
| TEMPO_LONG | Slower than current LT pace | Long controlled tempo, RPE 7–8 |
| TEMPO_CONTROLLED | From slower than LT toward LT as duration shortens | Never faster merely to match a label |
| THRESHOLD | Current same-protocol LT pace | RPE and recovery cross-check |
| TEMPO_FAST_SHORT | Near current LT pace | Short tempo only |
| INTERVAL_LONG | Current 3K–5K effort; current 5K pace is a conservative start when no 3K anchor exists | Rep should usually last 2–5 minutes |
| INTERVAL_1K_SHORT | Current 3K–5K effort | Verify duration and form |
| INTERVAL_800 | Current 3K–5K effort | Use direct anchor/history when available |
| REP_400_AFTER_LONG | Recent comparable short-rep pace or relaxed-fast RPE | More conservative after a long rep |
| REP_400_STANDARD | Recent comparable short-rep pace or relaxed-fast RPE | No universal offset from 5K pace |
| REP_600_FAST | Current 3K effort or relaxed-fast RPE | Fast but not sprinting |
| REP_400_HIGH_VOLUME | Slower end of demonstrated short-rep range | High-volume protection |
| PYRAMID_400 | Recent comparable short-rep pace | Context-specific |
| REP_200_FAST | Relaxed-fast, technically sound repetition | No universal numeric formula |
| REP_200_HIGH_VOLUME | Slower end of demonstrated 200m range | Preserve form across volume |
| INTERVAL_800_HIGH_VOLUME | Slower end of demonstrated 800m/5K range | High-volume protection |
| STRIDE_RELAXED | 15–25 seconds, no numeric requirement | RPE 8–9, never all-out |
| TT_5K | Self-paced current 5K assessment | Open conservatively; finish by RPE |

Calculate direct anchors internally in seconds/km, then convert once at the output boundary. Preserve original anchor precision. Do not manufacture numeric offsets for semantic/RPE-only codes.

If a required anchor is missing or inconsistent, output `numerical_target_unavailable` and use RPE/form guidance or choose another workout.

## 4. Workout classification

Assign one `dose_family` in this order:

1. Assessment/time trial.
2. Explicit current 10K/HM race-pace work.
3. Threshold/tempo purpose.
4. Interval family, then classify by intensity and rep duration.
5. Structured long run.

For interval families:

- Short repetition: rep usually under 2 minutes and faster than current 5K intensity.
- Long interval: rep usually 2–5 minutes around current 3K–5K/severe-domain intensity.
- A fixed distance does not guarantee a fixed stimulus. Change the rep distance or use a time-based variant if the expected duration misses the purpose.

## 5. Execution overrides

- Start a pace range at its slower edge.
- Let conversational control, RPE, form, terrain, heat, humidity, wind, altitude, sleep, and residual fatigue override the watch number.
- Do not use a universal weather or altitude pace correction.
- If two consecutive reps miss the intended range, form deteriorates, or RPE reaches the session ceiling early, reduce reps or end the quality segment.
- Do not lengthen recovery indefinitely merely to claim completion.

## 6. Recalibration

Reassess every 4–8 weeks or after a new standardized race/TT. This is a review interval, not automatic progression.

Update only the domain supported by the evidence. A better 5K may update short intervals but must not automatically update threshold, HM pace, or conversational pace.

Require two comparable successful sessions with appropriate RPE and normal 24–48 hour recovery before increasing a training-domain pace. Increase pace or quality volume, never both together.
