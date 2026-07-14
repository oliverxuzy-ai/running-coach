# Heart-Rate Zones

## Standard

Use heart-rate-reserve (Karvonen/HRR) zones for all plans, records, analysis, and dashboards.
Current values live in the workspace file `athlete/profile.md`; treat every number there as a dated snapshot and check its effective date.

- Boundary formula: `restingHR + percent × (maxHR − restingHR)`. Half-bpm boundaries round DOWN (the last bpm inside a zone is `floor(boundary)`); plans should state the Easy/LSD hard cap as `floor(70% boundary) + 1` ("first bpm of drift").
- Zone bands (HRR%): Z1 <60 (recovery) · Z2 60-70 (aerobic base, easy/LSD) · Z3 70-80 (tempo/sub-threshold) · Z4 80-90 (threshold/VO2max) · Z5 90-100 (max).
- Ignore watch/app automatic zones when they disagree with the profile's HRR table (device-default resting HR values are a common error source).
- Re-baseline rule: if the ~30-day device RHR baseline moves 3+ bpm away from the profile's resting HR, or a higher max HR is observed (race/test peak), recompute the zone table with the formula and update the profile's effective date before analyzing.
- Propagation on re-baseline: a new baseline invalidates every absolute number derived from the old one. In the same edit, (1) update the morning-gate absolute equivalents in the current/next week plan's gate table, (2) confirm gate deltas point at the new baseline, (3) note the change in the week's retro.

## Workout Anchors (zone semantics)

- Easy / LSD: average HR in Z2; a short late drift just above the Z2 cap is acceptable — do not sit in Z3.
- Threshold / tempo: target the profile's threshold band; late-rep drift above LTHR at held pace is passive cardiovascular drift, not a failed rep, as long as prescribed pace and reps are completed.
- VO2max intervals: hard segments reach Z4; brief Z5 touches acceptable; accumulate time near LTHR via rep structure, not by chasing max HR.

## Threshold Anchors

- LTHR (functional threshold HR) lives in `athlete/profile.md` as a physiological LT2 landmark, never a hard tempo ceiling. Keep heart-rate re-baselining separate from running-pace calibration.
- The active numerical threshold prescription lives in `athlete/pace-state.json`, keyed by domain and surface. A threshold pace shown in the profile, plan, or retro is a dated display snapshot/evidence pointer, never the source of truth.
- After a threshold block, race, or time trial, prepare exact same-domain evidence and invoke `recalibrate-running-paces`. A new capability result opens a review; it does not automatically activate a faster workout prescription or update unrelated pace domains.
