# Scenario-Specific Checklists

Choose one primary scenario from the plan. If there is no plan, infer it from the main-set structure and say so. Add a secondary scenario only when the workout deliberately combines stimuli. Apply these checks before provider-specific enrichment.

## Interval / VO2max

- Confirm rep count from the most reliable selected-primary evidence; HR streams take precedence over lap keys when lap markers undercount.
- Tabulate prescribed versus completed reps, pace/power range, hard-segment HR, recovery HR, and pass/fail against intent.
- Report fastest-to-slowest rep deviation and distinguish deliberate progression from uncontrolled fade.
- Measure hard-segment dwell at `HR ≥ LTHR−2` and `HR > LTHR`; never dilute it with warmup, cooldown, or recoveries.
- With a verified high-resolution pace/power stream, inspect the first 15–20 seconds of each rep for overshoot and the final reps for fade. Without streams, state that micro-execution could not be verified.
- A recovery that does not return to Z1–Z2 is context, not automatically a failed rep; judge it against recovery duration and whether subsequent reps degrade.

## Tempo / Threshold

- Isolate the continuous tempo block or work reps; compare HR with the profile's current LTHR and compare pace only with the matching active validated threshold/surface prescription in `athlete/pace-state.json`.
- Report HR rise at comparable pace/power and EF direction across the main set. Do not call passive late drift above LTHR a discipline failure when prescribed work is held.
- Compare first versus final third for pace/power stability; add cadence/form stability only when provider evidence supports it.
- Report threshold dwell and whether the athlete accumulated the intended duration without an early overshoot or late collapse.

## Easy / Recovery

- Report average HR, Z1/Z2 time, Z3 leakage, and whether late drift entered Z3. Brief spikes do not by themselves make the run too hard; quantify their duration.
- Judge pace only as the output of the HR/RPE constraint, with weather and terrain context when relevant.
- For a recovery run, flag intensity only when sustained leakage or strain conflicts with the recovery intent.
- Do not compute LSD-only margin/relative-intensity or treat an ordinary easy run as an aerobic durability field test.

## LSD / Long Run

- Isolate the steady segment and report Z2 discipline, late Z3 drift, EF, and aerobic decoupling. Preconditions and thresholds live in `derived-metrics.md`.
- Add margin / relative intensity from `margin-relative-intensity.md`.
- Compare first and second half pace/power/HR, but distinguish a planned progression from fade.
- Inspect the final 30% for rising HR cost, pace/power fade, or stops. Treat under-fueling or dehydration as candidate explanations only after checking duration, known intake, elevation, and weather.
- Add heat and hourly-weather context when conditions plausibly altered HR, pace, or decoupling.

## Race / Field Test

- Establish the test protocol, target, course, and whether the effort was sufficiently maximal before using it as `recalibrate-running-paces` evidence or predicting a race. Preserve its exact capability domain; do not directly rewrite threshold or another prescription.
- Report split strategy, late fade/kick, achieved versus target result, and confidence in the measurement.
- Route prediction and re-anchoring details to `race-prediction.md`; do not duplicate its formulas here.

## Treadmill / Indoor

- Skip GPS distance accuracy, GAP, course efficiency, and outdoor pace trends.
- Treat treadmill pace and distance as contextual, not a longitudinal anchor. Judge execution primarily by HR, RPE, duration, and verified power when useful.
- Analyze intervals from time, HR response, recovery, and machine settings when supplied.
- Do not compare indoor pace, running effectiveness, or decoupling directly with outdoor runs.
