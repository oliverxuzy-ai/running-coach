# Derived Metrics

Current values live in the workspace file `athlete/profile.md`; treat every number there as a dated snapshot and check its effective date.

Standard computations for per-run quality and multi-week trends. Load this file when computing EF, decoupling, HR price, time-in-zone / 80-20 audits, interval dwell, drift, or longitudinal trends. Load `training-load.md` separately for TRIMP/TSS/monotony/PMC.

Conventions: speeds in m/min unless stated; "steady segment" = mainset excluding warmup, cooldown, and pauses (trim any planned mid-session pauses recorded in `athlete/quirks.md` before computing anything); check `athlete/quirks.md` for this athlete's verified stream availability (cadence, device power) before promising form or W/kg metrics (see `data-sources.md`).

## Efficiency Factor (EF)

- Project convention: `EF = avg speed (m/min) ÷ avg HR` over the steady segment. Use GAP (grade-adjusted) speed when the route is hilly; flat local routes can use raw speed.
- Rising EF across comparable steady runs at the same HR = improving aerobic fitness (more speed per heartbeat).
- Only comparable like-for-like: similar duration, course, and weather. MANDATORY companion read: "did the run actually stay Z2" — Z3 drift and cool weather both inflate EF; heat deflates it. Never report an EF trend without the zone-discipline column next to it.
- Power EF (speed ÷ watts) needs weight normalization — skip unless weight and device power are verified available per `athlete/quirks.md`.

## Aerobic Decoupling (Pa:HR)

- Split the steady segment 50/50. `Decoupling % = (1 − EF_secondHalf / EF_firstHalf) × 100`.
- Bands: <5% solid aerobic durability at that intensity; 5-10% moderate limitation or acute fatigue/heat; >10% the effort was above current aerobic capability.
- Preconditions: steady effort >20 min; exclude pauses; meaningless on intervals.
- Attribution discipline: heat, sleep debt, and position in the training week shift decoupling at the same relative intensity — name them (pull `weather-context.md` when comparing across dates) before concluding "endurance limitation".

## HR Price And Cardiac Drift

- Cardiac drift: within a steady run, HR typically rises 10-20 bpm over 30-60 min; heat and dehydration amplify. Decoupling % is its normalized readout.
- HR price = HR cost at a reference pace (e.g. avg HR at a fixed easy reference pace), tracked across weeks. Falling HR price at matched pace = the polarization payoff (the per-km cost drops). Use matched-pace outdoor easy runs only.

## Interval Quality

- True stimulus metric: dwell seconds — accumulate stream seconds at HR ≥ (LTHR − 2) and separately > LTHR (LT2 landmark), from the profile, and report per-rep placement, not just totals.
- Verify rep count from the HR stream, not lap keys — lap keys have been observed to undercount reps (e.g. an 8-rep session showing 6 clean laps).
- Real-acceleration check: a claimed negative split is confirmed by rising outdoor power (device_watts) alongside falling pace; without it, suspect terrain/GPS.
- Late-rep HR drift above LTHR at held pace = passive cardiovascular drift, not a discipline breach (see `heart-rate-zones.md` anchors).

## 80/20 Polarization Audit (weekly)

Two calibers — ALWAYS label which one a number uses:

1. Session-count caliber: quality sessions ÷ total sessions, target ~≤20-25%.
2. Time-in-zone caliber (the honest one): minutes in Z1+Z2 ÷ total run minutes from HR streams, target ≥~75-80%. Whole-run average HR hides Z3 — a run whose whole-run average sits at the Z2 cap can still spend half its time in Z3.

Also compute the easy/LSD-only subset: its Z3 minutes = grey-zone leakage. Tally leaked minutes and name the worst sessions. (Illustrative failure mode: the session caliber can pass — e.g. ~24% quality by count — while the time-in-zone caliber fails badly, with Z1+Z2 well under target and hundreds of Z3 minutes leaked on easy/LSD days. When the two calibers disagree, trust the time-in-zone one.)

## AeT Drift Field Test

Empirically validates the Z2 ceiling (the profile's Z2 cap): after warmup, 60 min steady at a fixed HR on flat ground; drift = (avgHR₂ − avgHR₁)/avgHR₁ × 100 across the two 30-min halves (or pace-drift at fixed HR). 0-3.5% = below AeT (retest ~5 bpm higher); 3.5-5% = at AeT; >5% = above. Schedule as an easy-week field test, not extra intensity.

## Monthly Longitudinal Trend

Once a month, tabulate per month: volume (km), easy-run avg HR, easy pace, easy EF, quality-session count, time-in-zone split. Check volume ramp stayed ≤~10%/week. This is the "is the base actually improving" view that single weeks can't show.

## Optional Fun

Eddington number (max E such that ≥E runs of ≥E km): a durable long-horizon consistency metric; compute on request only.
