# Calibration output contract

Return the deterministic JSON result plus a concise explanation in the user's preferred language.

## Required result fields

| Field | Meaning |
|:---|:---|
| `schema_version` | `running-pace-calibration-output.v1`. |
| `decision` | `HOLD`, `PROVISIONAL`, `VALIDATED`, `ROLLED_BACK`, or `STALE`. |
| `review_domain` | Only the domain evaluated. |
| `unit` | Unit for every numeric pace. |
| `capability_anchor` | Resulting anchor, status, confidence, and provenance. |
| `training_prescription` | Current, candidate, rollback, resulting pace, and state. |
| `evidence_summary` | GREEN/YELLOW/RED counts plus used, supporting, and rejected IDs with reasons. |
| `unaffected_domains` | Every other prescription domain. |
| `next_action` | Validation or reassessment instructions and stop/rollback conditions. |
| `generator_handoff` | Whether a normal plan generator may consume a numerical pace. |
| `warnings` | Safety, uncertainty, scope, and product-rule notes. |

## Capability anchor

The anchor object must expose:

- `anchor_type`
- `pace_seconds_per_unit`
- `status`: `VALIDATED`, `PROVISIONAL`, `STALE`, or `UNAVAILABLE`
- `confidence`: `high`, `medium`, `low`, or `stale`
- `source_evidence_ids`
- `protocol_id`
- `surface`

Do not rename a field estimate as a laboratory threshold. When no eligible direct benchmark was supplied, retain the existing capability anchor unless it is stale.

## Training prescription

The prescription object must expose:

- `previous_pace_seconds_per_unit`
- `candidate_pace_seconds_per_unit`
- `resulting_pace_seconds_per_unit`
- `rollback_pace_seconds_per_unit`
- `state`: `VALIDATED`, `PROVISIONAL`, `STALE`, or `UNAVAILABLE`
- `record_action`: `UNCHANGED`, `CREATE_PROVISIONAL`, `ACTIVATE`, `SUPERSEDE`, `RESTORE`, or `INVALIDATE`

For `PROVISIONAL`, the resulting normal-plan pace remains the previous validated pace; the candidate is available only to the named validation action. For `ROLLED_BACK`, the candidate is never the resulting pace.

## Evidence transparency

List every evidence ID exactly once in `used`, `supporting`, or `rejected` and attach a machine-readable reason. Examples include:

- `cross_domain`
- `goal_is_not_current_ability`
- `surface_mismatch`
- `protocol_mismatch`
- `context_confounded`
- `candidate_only_source`
- `missing_observations`
- `eligible_direct_benchmark`
- `eligible_training_session`

Do not claim that a population reliability statistic proves an individual's change. If a personal typical error was supplied and the change falls within it, state that the result is unresolved.

## Next action

For a provisional faster pace, specify one familiar same-domain trial with unchanged quality volume, recovery density, frequency, and weekly volume. Define:

- GREEN: completion, intended RPE, stable form/splits, no pain/illness, normal 24/48-hour observations.
- YELLOW: keep provisional and repeat after normal recovery.
- RED: stop the trial and restore the rollback point.

Do not prescribe a new workout structure; name only the validation requirements. The separate plan skill selects the workout.

If the recorded validation work pace does not match the candidate within the documented arithmetic tolerance, keep the result provisional regardless of the session's apparent success. A pain or illness signal remains a stop/review signal even when protocol, surface, or environment fields are incomplete.

## Generator handoff

`generator_handoff.ready` is true only when the resulting normal-plan prescription is a usable validated pace and no safety/staleness gate is active. During `PROVISIONAL`, this may be the unchanged prior validated prescription; the candidate itself remains excluded from the patch and is available only through `next_action` for one validation session.

A trustworthy slower same-definition capability result also blocks handoff of an unreconciled old prescription. Supply and validate the conservative replacement rather than continuing to export the old target.

The handoff patch contains only:

```yaml
review_domain:
unit:
pace_seconds_per_unit:
status: validated
source_anchor_type:
validated_at:
surface:
```

It must never include provisional candidates, rejected evidence, health details, source-athlete identity, full history, or a local path.

## Conversational domain

For `review_domain: conversational`:

- `decision` is `HOLD`;
- numerical candidate and handoff patch are absent;
- explain the execution target as `conversational pace`, optionally with full-sentence breathing and CR10 RPE 2–4;
- do not expose a compulsory numeric easy pace.
