# Overtraining And Recovery

Current values live in the workspace file `athlete/profile.md`; treat every number there as a dated snapshot and check its effective date.

## Canonical Morning Readiness Gate

This is the single authoritative go/no-go model. Weekly-plan gate tables and `plan/README.md` must reference or restate THIS rule; when any document disagrees, this file wins. Run the gate only when the user asks for a pre-training readiness read (e.g. "check today's recovery") AND today's planned session has not been run yet — never proactively, never on a schedule. If today's training already happened, do a normal recovery analysis instead of a gate verdict.

All inputs are judged against one selected recovery provider's own rolling baseline — never absolute cross-device numbers or a spliced Garmin/WHOOP series (see `data-sources.md`).

Inputs:

1. The selected recovery primary's consistent provider-native daily RHR metric vs its ~30-day rolling baseline (per `athlete/profile.md`; re-fetch the same metric path per the re-baseline rule in `heart-rate-zones.md`).
2. Provider-native HRV from that same recovery primary: 7-day rolling mean vs normal band = 30-60-day mean ± 0.5 × day-to-day CV (fallback: ± 0.75 × SD of the available window). A single day is noise; the band is the signal.
3. Sleep: last night vs 7-day mean; 7-day mean itself. (Consistency % is weekly context — it feeds the Weekly Structural Checks below, not the daily verdict.)
4. Subjective 15-second check (Hooper-style): sleep quality, fatigue, muscle soreness, stress — each 1-7 (1 = very good). Ask the user; do not skip. Subjective markers move earlier than HR/HRV.
5. Niggles: any localized pain (see Niggle Rules below).

Verdict:

| State | Verdict | Action for today's planned session |
|---|---|---|
| Everything inside bands, subjective normal | green | Run as planned |
| ONE of: RHR +2-3 bpm over baseline (single day); single-day HRV below band; any Hooper item worse by ≥2; sleep 5.5-6h before a hard day | amber | Keep the session but trim — quality: cut one rep or drop pace one notch; LSD: trim 1-3 km and/or harden the HR cap |
| ANY of: RHR +3 bpm or more for 2+ consecutive days; 7-day HRV mean outside band; sleep <5.5h before a quality session or the LSD; localized pain ≥2/3; feeling sick | red | Downgrade to easy Z2 or rest; move the quality session within the week per plan rules (swap, don't silently delete) |

Interpretation rules:

- A single low-HRV morning = watch, not abort.
- An abnormally HIGH HRV outside the band is also amber-for-review (parasympathetic saturation / rebound in trained athletes) — not an automatic green light to smash.
- Never gate on WHOOP Recovery %, Garmin Training Readiness, or another proprietary composite; it is a secondary glance. Decide on raw provider-native HRV / RHR / sleep vs their own baselines.
- Never stack more than 2 consecutive hard days. Two consecutive red mornings → full rest or Z1 walk regardless of what the plan says.
- Fever or systemic illness symptoms: rest. No gating arithmetic.
- Short history: when device history is shorter than a stated window, use all available data (minimum ~14 days) and say which window was actually used — never pretend the full window exists.
- Outdoor sessions: today's hourly weather may shape the ACTION (timing advice, heat framing per `weather-context.md`) but never the green/amber/red verdict itself.
- Absolute equivalents: weekly plans may print them for convenience but must compute them from the profile baseline and state the baseline they assume (propagation rule in `heart-rate-zones.md`).

## Personal Warning Signature (chronic red light)

Treat this combination as a structural red light, distinct from a single bad morning. The default signature:

- RHR 3-5 bpm above baseline for at least three consecutive days, AND
- HRV trending down over the same window, AND
- Running performance or VO2max has plateaued and then turns down.

The athlete's own signature lives in `athlete/profile.md` → Warning Signature, seeded by coach-init's history scan and refined by retros. When the signature appears, reduce load immediately rather than waiting for illness.

## Weekly Structural Checks

Run these in every weekly retro (methods in `training-load.md`):

- Training monotony >~2.0 with high weekly load = illness-pattern red flag — the classic case is several flat peak-load weeks with no rest-day variance. Protect at least one true rest day; that is what keeps monotony low.
- Weekly load %-change vs prior week ≤~10% is the primary progression rail. ACWR 0.8-1.3 is a loose descriptive band only — it is NOT a validated injury predictor; never report a ratio alone as "you will get hurt".
- Sleep: 7-day mean <6h or consistency <~50% caps how much intensity the next week should schedule. Naps 20-90 min (ending ≥30 min before training) are a legitimate, structured mitigation for this athlete — recommend them on hard or sleep-short days, don't treat them as failure.

## Niggle Rules

- Log every localized ache in `record/niggle-log.md` (date, region, severity 0-3, warms-up-vs-worsens, context).
- Severity ≥2, or any pain that worsens as a run continues → treat as a red gate for the next hard session, same as an autonomic red. Localized knee pain mid-run → slow or cut the run immediately.
- In the weekly retro, correlate recurring locations against the prior 7-14 days: volume step, new stimulus (e.g. threshold rep length), treadmill share, shoe age (`data-sources.md` shoe tracking).

## Early NFO/OTS Markers Beyond HR/HRV

- Mood: loss of vigor + rising fatigue precede measurable HRV or performance drops. The weekly retro includes a one-line mood/vigor check; a worsening trend is amber even when HRV looks fine.
- Performance probe: if gates stay ambiguous for a week+, run a repeatable submax probe (2km at a fixed easy pace, compare HR) or read the EF trend (`derived-metrics.md`). Stagnation-then-regression alongside amber signals = treat as red.

## Autonomic Trend Methods

- HRR (1-min post-exercise HR drop, "HR Recovery" column): higher = better parasympathetic reactivation; read as a multi-week trend, never single values. Caution: two differently-defined HR-recovery series can coexist (per-session raw values vs a smoothed/transcribed series); when it is unresolved whether they are the same metric, never mix them in one trend.
- RHR baseline: the selected recovery primary's ~30-day rolling mean is the working baseline; another device may cross-check when values align but cannot fill the series silently.

## Load-Planning Discipline

Canonical load/deload/progression numbers live in `weekly-plan-gen/references/training-rules.md` (single source; do not restate values here). Related: strength and interval load are under-represented by HR metrics — quantify them with sRPE per `training-load.md`.

## Adjustment Guidance

- If the red-light signature appears, reduce load immediately rather than waiting for illness.
- Downgrade hard workouts before cutting all movement; easy Z1/Z2 vs full rest depends on symptoms and recovery state.
- Do not schedule intensity because the plan says so when recovery data says no — and do not delete quality silently: swap it within the week and record why.
