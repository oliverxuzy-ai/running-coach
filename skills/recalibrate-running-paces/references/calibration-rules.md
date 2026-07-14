# Calibration rules

## Contents

1. Separation of records
2. Evidence hierarchy
3. Review triggers
4. Comparability
5. Session reactions
6. Assess state machine
7. Validate state machine
8. Confidence
9. Domain isolation
10. Load-axis control

## 1. Separation of records

Maintain three distinct concepts:

1. **Capability anchor**: a measured performance or explicitly defined physiological/field-test construct.
2. **Training prescription**: a pace used for one workout domain.
3. **Session reaction**: GREEN, YELLOW, or RED evidence about whether a prescription was tolerated.

A benchmark can validate a capability anchor while the derived training prescription stays provisional. Do not overwrite a previous validated prescription until the candidate is validated or a trustworthy slower benchmark requires a conservative adjustment.

Persistent record states are `validated`, `provisional`, `stale`, and `none`. Review decisions are `HOLD`, `PROVISIONAL`, `VALIDATED`, `ROLLED_BACK`, and `STALE`.

## 2. Evidence hierarchy

Use same-domain evidence in this order:

1. Same-distance race, repeated standardized TT, or same-protocol laboratory/field test.
2. First standardized direct test with protocol and context recorded.
3. A trend of comparable successful same-domain training sessions.
4. Adjacent-distance or device estimate as a candidate requiring confirmation.

Goal time is never a current-fitness anchor.

For a training-trend proposal, inspect at most the five most recent eligible same-domain sessions and require at least three GREEN sessions with numeric reviewed work-segment pace that actually supports the explicit candidate. A source supports the candidate only when its work-segment pace is no slower than the candidate by more than the one-second arithmetic tolerance. This is a conservative product decision, not a universal physiological threshold.

A direct benchmark does not justify a universal workout offset. Use its measured pace only when the benchmark definition directly matches the prescription, or require an explicitly supplied candidate grounded in demonstrated training or an external domain-specific method.

## 3. Review triggers

Open a review after a new race or standardized test, at a training-block transition, when comparable same-domain sessions show a consistent trend, after repeated YELLOW/RED reactions, or after a material illness, injury, interruption, surface, equipment, or protocol change.

As a product prompt, ask for a review about every 4–8 weeks during continuous training. The calendar opens a review only; it never authorizes an automatic pace increase or makes an otherwise representative anchor stale by itself.

## 4. Comparability

Reject evidence for activation when:

- `supports_domain` differs from the review domain;
- protocol or surface is explicitly `different`;
- a treadmill result targets outdoor/track, or the reverse;
- a threshold definition or protocol has silently changed;
- the record is a goal time.

Downgrade to supporting-only/YELLOW when environment, preparation, protocol, surface, recovery, or completion details are unknown. Mark heat, humidity, wind, altitude, elevation, fatigue, illness, or poor preparation as confounding instead of applying a universal pace correction.

Do not automatically lower an anchor from a context-confounded slow result.

If a benchmark includes a personal typical error estimated from repeated same-protocol tests, treat a change no larger than that error as uncertain. The fresh result may refresh the dated capability observation, but it cannot by itself justify a changed training prescription. Without a personal error estimate, never substitute a fixed population percentage or seconds-per-unit threshold.

## 5. Session reactions

### GREEN

A comparable training session is GREEN only when all are true:

- completed as prescribed;
- target RPE/effort was met on a named scale;
- pacing is stable or any fade was explicitly planned;
- form remained stable;
- actual RPE was recorded on a named scale and matched the intended effort;
- no pain or illness signal;
- both 24-hour and 48-hour observations are normal;
- no material context confound.

A direct benchmark can be GREEN without being an ordinary training success when its protocol was complete, context was comparable, and no pain, illness, serious pacing failure, or form deterioration occurred.

### YELLOW

Use YELLOW for incomplete context, unknown recovery, unexpectedly high effort, mild unplanned fade, delayed recovery, or a confounded environment without a safety signal. YELLOW never validates a faster prescription by itself.

### RED

Use RED for a failed provisional trial with non-completion, significant unplanned fade, deteriorated form, pain, illness, or materially abnormal recovery. A RED trial rolls back only the reviewed prescription domain; it does not reduce every capability anchor.

Safety-gate symptoms are handled before this classification and stop ordinary calibration. A pain or illness signal inside any same-domain direct benchmark or training record also pauses activation and numerical handoff even when current readiness or comparability fields appear clear; resolve the discrepancy explicitly rather than guessing that the signal has cleared.

## 6. Assess state machine

Apply rules in this order:

1. Safety gate triggered: do not activate a pace; use `STALE` when continuity is materially broken, otherwise safety `HOLD`.
2. Conversational domain: `HOLD`; never create a compulsory numeric easy pace.
3. Material interruption/change with no fresh eligible direct benchmark: `STALE`.
4. No candidate or candidate equals the current prescription: `HOLD`.
5. Goal-only, cross-domain, or otherwise insufficient evidence: `HOLD`. An adjacent/device estimate needs an explicit candidate and stays low-confidence provisional until two GREEN trials; it can never activate a pace by itself.
6. Faster candidate while another load axis has increased: `HOLD`.
7. Candidate change is within a supplied personal same-protocol typical error: `HOLD` pending another comparable result.
8. Trustworthy same-domain direct benchmark supports a **slower** prescription: `VALIDATED` may apply immediately as a conservative down-adjustment.
9. Trustworthy same-domain direct benchmark supports a faster prescription: `PROVISIONAL` pending one controlled same-domain validation session.
10. At least three GREEN sessions among the five latest eligible same-domain sessions support an explicit candidate: `PROVISIONAL`.

When a clean direct result is a first standardized TT/field test, retain its exact named construct and use medium capability confidence rather than the higher confidence of a repeated same-protocol test. The derived faster training prescription still remains provisional.

If a trustworthy same-definition benchmark is slower than the prior capability but no supported replacement prescription was supplied, keep the review at `HOLD` and block normal-plan handoff of the old numeric prescription until that domain is reconciled. Do not silently keep prescribing against a capability anchor that has just been superseded downward.

## 7. Validate state machine

Validation requires a candidate and at least one same-domain training-session record whose reviewed work-segment pace matches that candidate within the documented arithmetic tolerance while other load axes were held constant.

Apply rules in this order:

1. Safety gate or material interruption/change after the proposal: `STALE`; a new benchmark does not rescue the old provisional trial in `validate` mode.
2. Any eligible RED trial: `ROLLED_BACK` to the prior validated prescription.
3. Any non-pace load axis changed during the trial: remain `PROVISIONAL`; attribution is unclear.
4. At least one eligible GREEN trial and no RED trial: `VALIDATED`.
5. Only YELLOW or insufficient observations: remain `PROVISIONAL` and repeat without increasing another axis.

When rolling back, restore only a known prior validated prescription. If no rollback point exists, numerical targeting becomes unavailable rather than inventing a pace.

## 8. Confidence

Confidence labels describe evidence quality, not medical certainty:

- `high`: repeated comparable direct benchmark or same-protocol laboratory result plus clean context.
- `medium`: a clean first direct benchmark, a validated field estimate within its named protocol, or a multi-session training trend.
- `low`: indirect estimate, incomplete context, or insufficient same-domain training evidence.
- `stale`: continuity was materially disrupted and no fresh direct benchmark replaces the old anchor.

Do not automatically lower confidence solely because a fixed number of calendar weeks elapsed. Date triggers a review; continuity and evidence determine validity.

## 9. Domain isolation

Evidence updates only `review_domain`.

- A 3K/5K result may inform `short_interval` when explicitly reviewed; it does not automatically update threshold or HM pace.
- A threshold result updates only its exact named construct and associated threshold prescription.
- A 10K or HM result does not create a numeric conversational pace.
- `rolling` and `steady` have no universal exact conversion from one race result; use RPE/form guidance when a direct prescription is unavailable.

Always list unaffected domains in the result.

## 10. Load-axis control

Load axes are pace/intensity, quality volume, recovery density, frequency, and weekly volume.

For a faster candidate, change only pace during the validation trial. Keep the familiar session structure, repetitions, recovery, frequency, and surrounding weekly load as stable as practical. This rule improves attribution and is a conservative product control; it is not claimed as a proven injury-prevention law.

Improvement does not require an immediate pace change. More work at the same pace, lower RPE, steadier splits, or better recovery can be recorded as progress while the decision remains `HOLD`.
