# Race Prediction And Test Protocol

Goals, heart-rate baselines, and capacity context live in `athlete/profile.md`; numerical hard-session prescriptions live in `athlete/pace-state.json`. Treat profile, plan, and retro values as dated snapshots.

Load this file when predicting race/time-trial results (e.g. the profile's target race), planning a taper or test day, or re-anchoring after a race/test.

## Prediction Methods

Report a range from at least two methods and state each method's input. Never present a single number.

1. VDOT (primary). From a recent all-out or near-max effort at speed v (m/min) lasting t (min):
   - `VO2 = −4.6 + 0.182258·v + 0.000104·v²`
   - `%VO2max = 0.8 + 0.1894393·e^(−0.012778·t) + 0.2989558·e^(−0.1932605·t)`
   - `VDOT = VO2 ÷ %VO2max`. Predict the target distance by solving the same pair for the target time (iterate) or use Daniels tables.
   - Cross-check VDOT against the Apple Watch VO2max reading: a gap is informative (running economy, Apple's known underestimation at higher fitness, heat-suppressed readings) — not an error to reconcile away.
2. Riegel: `T2 = T1 × (D2/D1)^1.06`. Interpolation and nearby distances only (5K↔10K); with 2+ recent results, fit a personal exponent. Optimistic for large extrapolations.
3. Critical Speed (often the best fit — built from sessions the program already produces): take ≥2 maximal-quality efforts of 3-15 min (e.g. a 3-5 min VO2 rep and a 10-15 min threshold rep; best mean speeds from laps/streams), linear-fit `distance = D′ + CS·t`. CS (m/s) ≈ sustainable threshold speed; D′ = anaerobic capacity (m). Target-race prediction: solve `D_target = D′ + CS·t` for the target distance (e.g. `5000 = D′ + CS·t` for a 5K). Use CS only as a sanity check or named candidate against the matching active validated threshold prescription; do not activate it directly.

Corrections:

- Endurance discount: required endurance grows ~distance^1.23. For a short target (5K) with adequate LSD volume in the legs, no discount. For 10K+ predictions off current volume, discount and say so.
- Heat: predictions assume ≤~15°C apparent temperature; apply the heat tax from `weather-context.md` for the actual forecast window.

## Test-Day Protocol

- Preconditions: morning gate green (canonical gate in `overtraining.md`); apparent temperature ≤~24-26°C at start, else postpone or re-time; flat, measured, uninterrupted route (no long signal waits).
- Warmup: ~15 min easy + 2-3 × 20s strides; 2-3 min standing rest before the start.
- Pacing: first km at target pace +3-5 s/km, aim negative split; do NOT bank time. HR will sit above LT2 (above LTHR) for most of the test — expected, not a stop signal.
- Abort criteria: localized pain ≥2/3, dizziness/chest discomfort, or HR behaving anomalously vs effort → stop; a postponed test costs a week, an injury costs a block.
- Record: time, avg/max HR, splits, conditions (hourly weather per `weather-context.md`), RPE, shoes.

## Taper Week (before a test)

- Volume −40-50% vs the prior normal week; NO hard LSD the weekend before.
- Keep one short quality touch 3-4 days out (e.g. 3×1km @ threshold or 4-5×30s @ 5K effort) — everything else Z1-Z2.
- Protect sleep aggressively; where sleep is the athlete's binding constraint (see `athlete/quirks.md`), guard it above all else.
- The taper/test week must be materialized as a normal `plan/week-*.md` (via weekly-plan-gen) no later than ~10 days before the test.

## Post-Test Re-Anchor Checklist

Run immediately after the test analysis:

1. Pace review: preserve the race/test's exact capability domain and build a `recalibrate-running-paces` evidence record. A CS/VDOT-derived threshold or adjacent-distance value is a candidate, not an automatically validated threshold prescription. Run a separate same-domain review for every proposed use and write accepted state only to `athlete/pace-state.json`.
2. Max HR: if the test peak exceeded the profile's current max HR, update `heart-rate-zones.md` per its re-baseline rule, including the propagation step.
3. Recompute VDOT and CS with the result; log the race time + date as the new PB reference.
4. Recalibrate the VO2max model anchors (see the fitness-model skill).
5. Generate the next week with `weekly-plan-gen` from active validated pace state. If the user explicitly wants a new self-contained Week 1-12 program, invoke `generate-running-plan` separately and collect its additional required inputs.
