# Calibration input contract

## Contents

1. Scope and missing-data policy
2. Top-level fields
3. Current records
4. Candidate prescription
5. Readiness and continuity
6. Evidence records
7. Evidence-specific requirements

## 1. Scope and missing-data policy

One input evaluates one prescription domain on one target surface. Never combine several domains in one decision.

Required runtime input is JSON conforming to `calibration-input.schema.json`. Use `null` or `unknown` only where the schema allows it. Do not infer personal facts that the runner did not provide. Missing comparability, completion, RPE, or recovery signals reduce evidence strength; they are not silently treated as GREEN.

The input, result, and persistent pace state must live outside the entire running-coach plugin repository.

## 2. Top-level fields

| Field | Meaning |
|:---|:---|
| `schema_version` | Must be `running-pace-calibration-input.v1`. |
| `mode` | `assess` for a new proposal; `validate` for an existing provisional trial. |
| `review_date` | ISO date used to order evidence, not to apply a universal expiry limit. |
| `unit` | `km` or `mile`; every numeric pace in the file uses this unit. |
| `review_domain` | Exactly one prescription domain. |
| `target_surface` | `outdoor`, `track`, or `treadmill`. |
| `current_anchor` | Current capability measurement for this domain. |
| `current_prescription` | Current training prescription and rollback point. |
| `candidate_prescription` | Proposed numeric prescription, or `null` when none can be justified. |
| `readiness` | Safety and material-continuity signals. |
| `load_context` | Load axes changed during proposal or trial. |
| `evidence` | Benchmark and training records used in this review. |

Allowed `review_domain` values:

- `short_interval`
- `threshold`
- `pace_10k`
- `pace_hm`
- `rolling`
- `steady`
- `conversational`

`conversational` exists only so the workflow can explicitly refuse a compulsory numeric easy target.

## 3. Current records

### Capability anchor

`current_anchor` records what was measured, not what a workout should prescribe.

| Field | Rule |
|:---|:---|
| `anchor_type` | One explicit physiological or performance definition, or `none`. |
| `pace_seconds_per_unit` | Positive number in the top-level unit, or `null`. |
| `measured_at` | ISO date, or `null`. |
| `source_type` | Evidence type that established the anchor, or `none`. |
| `protocol_id` | Stable local identifier for the exact test protocol, or `null`. |
| `surface` | Surface on which it was established, or `unknown`. |
| `status` | `validated`, `provisional`, `stale`, or `none`. |

Allowed `anchor_type` values:

- Direct performance: `pace_3k`, `pace_5k`, `pace_10k`, `pace_hm`.
- Explicit threshold concepts: `lt1`, `lt2`, `mlss`, `critical_speed`, `vt1`, `vt2`.
- Field or device estimates: `field_threshold_30min`, `device_threshold`.
- `none`.

Do not rename one concept as another. A field estimate may become reliable within its own repeated protocol without becoming a laboratory lactate measurement.

### Training prescription

`current_prescription` records the pace currently used in the reviewed workout domain.

| Field | Rule |
|:---|:---|
| `pace_seconds_per_unit` | Positive number, or `null` when numerical targeting is unavailable. |
| `status` | `validated`, `provisional`, `stale`, or `none`. |
| `validated_at` | ISO date when status is `validated`; otherwise it may be `null`. |
| `source_anchor_type` | Anchor definition supporting the prescription, `same_domain_training` after a training-only validation, or `none`. |

The current validated prescription is the rollback point. A provisional prescription must not replace that rollback record before validation.

## 4. Candidate prescription

Use `null` if no exact candidate can be supported. The calibrator never invents a fixed pace offset.

When present, `candidate_prescription` contains:

| Field | Rule |
|:---|:---|
| `pace_seconds_per_unit` | Proposed same-domain pace in the top-level unit. |
| `basis` | `direct_benchmark`, `training_trend`, `adjacent_estimate`, `device_estimate`, or `coach_judgment`. |
| `source_evidence_ids` | In `assess`, non-empty IDs from the current evidence array. In `validate`, historical proposal-source IDs that are intentionally not repeated as new validation evidence. |
| `rollback_pace_seconds_per_unit` | Previous validated prescription, or `null` if none exists. |
| `provisional_started_at` | ISO date when the trial began; required in `validate`, otherwise `null` or the proposal date. |

A faster candidate has fewer seconds per unit. A slower candidate has more seconds per unit. A candidate derived from an indirect estimate remains unsupported until same-domain evidence validates it.

## 5. Readiness and continuity

All readiness fields are required booleans:

- `gait_altering_pain`
- `returning_from_injury`
- `systemic_illness`
- `chest_pain`
- `fainting`
- `unusual_breathlessness`
- `material_training_interruption`
- `material_change_since_anchor`

The first six are safety gates. Add `continuity_changed_at` as an ISO date when either material-continuity boolean is true; otherwise it may be `null`. A direct benchmark can replace the old anchor after a continuity break only when it occurred after this date. No universal interruption-length threshold is assumed.

`load_context.changed_axes` is an array containing any of:

- `pace`
- `quality_volume`
- `density`
- `frequency`
- `weekly_volume`

For `assess`, `pace` may name the proposed change; a faster candidate is held only when another axis was also increased. For `validate`, a trial is attributable only when `pace` was the sole changed axis; a slower safety adjustment may reduce multiple axes.

## 6. Evidence records

Every evidence item has:

| Field | Meaning |
|:---|:---|
| `id` | Unique within the input. |
| `type` | Source category. |
| `date` | ISO date no later than `review_date`. |
| `supports_domain` | Domain the evidence directly supports. |
| `anchor_type` | Measurement definition, or `none`. |
| `pace_seconds_per_unit` | Direct measured pace when available, otherwise `null`; for a training session, use the reviewed work-segment pace rather than whole-run average. |
| `raw_result` | Optional exact distance, distance unit, and elapsed seconds; kept in runtime input only. |
| `protocol_id` | Exact protocol identifier, or `null`. |
| `surface` | `outdoor`, `track`, `treadmill`, or `unknown`. |
| `prior_comparable_count` | Number of earlier comparable repetitions of the same protocol. |
| `personal_typical_error_seconds_per_unit` | Optional non-negative error estimated from repeated personal tests; never substitute a population threshold. |
| `comparability` | Protocol, surface, environment, and preparation judgments. |
| `outcome` | Completion, pacing, form, RPE, recovery, pain, and illness observations. |

Evidence `type` values:

- `race`
- `standardized_time_trial`
- `lab_test`
- `field_test`
- `comparable_training_session`
- `adjacent_distance_estimate`
- `device_estimate`
- `goal_time`

Comparability fields:

- `protocol`: `same`, `comparable`, `different`, or `unknown`.
- `surface`: `same`, `comparable`, `different`, or `unknown`.
- `environment`: `comparable`, `confounded`, or `unknown`.
- `preparation`: `comparable`, `confounded`, or `unknown`.

Outcome fields:

- `completed`: `true`, `false`, or `null`.
- `protocol_complete`: `true`, `false`, or `null`.
- `pacing`: `stable`, `planned_fade`, `mild_unplanned_fade`, `significant_fade`, or `unknown`.
- `form`: `stable`, `deteriorated`, or `unknown`.
- `rpe_scale`: `cr10`, `borg_6_20`, `other`, or `null`.
- `rpe`: a value valid for the named scale, or `null`.
- `expected_rpe_met`: `true`, `false`, or `null`.
- `recovery_24h` and `recovery_48h`: `normal`, `delayed`, or `unknown`.
- `pain` and `illness`: booleans, or `null` when the session-specific observation is unknown. Unknown prevents GREEN; do not infer it from another field.

Do not compare raw RPE values across unnamed or different scales.

## 7. Evidence-specific requirements

- A direct benchmark (`race`, `standardized_time_trial`, `lab_test`, `field_test`) needs an explicit anchor type, a completed protocol, and either a numeric pace or an exact `raw_result` from which pace can be calculated.
- When `raw_result` is present, the calibrator computes average pace in the top-level unit. If an explicit pace is also present, a discrepancy over one second per unit is treated as an arithmetic/input error, not as a performance threshold.
- In `validate`, the training record's reviewed work-segment pace must match the candidate within one second per unit. This is an input/rounding tolerance, not a claim about meaningful performance change.
- A threshold benchmark needs an explicit protocol ID. Different threshold definitions or protocols are not interchangeable.
- `comparable_training_session` needs completion, expected-RPE, form, and recovery observations to become GREEN.
- A GREEN training-trend source also needs a numeric reviewed work-segment pace. To support a candidate, that pace must be no slower than the candidate by more than the one-second arithmetic tolerance; a GREEN session with `pace_seconds_per_unit: null` cannot support an arbitrary candidate.
- A first standardized TT or field test may measure a useful capability, but its confidence remains below a repeated same-protocol test.
- `adjacent_distance_estimate` and `device_estimate` are candidate-only evidence. They cannot activate a prescription alone.
- `goal_time` is never evidence of current ability.
- For indirect evidence, `comparability.protocol` compares the estimate with prior runs of its own method; it does not claim that a watch/App protocol equals a laboratory protocol.
- A `goal_time` record's `supports_domain` names the domain the user attempted to change, even though the goal will be rejected as current-ability evidence.
- Evidence from another `supports_domain` is rejected for this decision. Open a separate review for that domain.
- An older direct result cannot supersede a newer current anchor, and a different anchor definition cannot silently replace the current one. Open a separate named-anchor review when changing definitions.
- A treadmill result does not update an outdoor or track prescription without target-surface validation.
