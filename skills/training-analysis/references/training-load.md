# Training Load

Heart-rate baselines and capacity context live in `athlete/profile.md`; numerical hard-session pace prescriptions live in `athlete/pace-state.json`. Treat profile, plan, and retro values as dated snapshots.

Load quantification methods. Load this file for session/weekly load, monotony & strain, CTL/ATL/TSB, ACWR questions, and load-progression checks.

One-unit rule: pick ONE load unit per analysis and state it. Options below; sRPE is the only unit that prices strength sessions honestly — HR-based units under-count strength and intervals.

## Session Load

- Banister TRIMP (HR-only; right for treadmill/paceless runs): `TRIMP = minutes × ΔHR × 0.64·e^(1.92·ΔHR)` where `ΔHR = (avgHR − RHR)/(maxHR − RHR)`. Fetch current RHR/maxHR from `heart-rate-zones.md` at analysis time (do not hardcode the athlete's RHR/maxHR in outputs). Weakness: whole-session average — poor for intervals.
- Edwards TRIMP (zone-weighted; right for intervals): `Σ (minutes in Zi × i)` for i = 1..5 using the HRR zone table.
- rTSS (pace-based; right for outdoor steady/quality runs): `IF = GAP_speed ÷ threshold_speed`; `rTSS = (moving_seconds × GAP_speed × IF) ÷ (threshold_speed × 3600) × 100`. Threshold speed = the matching active validated outdoor threshold prescription in `athlete/pace-state.json` (see `heart-rate-zones.md`). If no such entry exists, do not compute pace-based rTSS; use another declared load unit instead.
- sRPE: ask the user for RPE 0-10 (~30 min post-session); `load = RPE × minutes`. Use for strength days and any session with unreliable HR/pace. When the user hasn't given RPE, say so rather than inventing one.
- Whoop day strain is acceptable as a convenience daily unit but is proprietary; don't mix it with the units above in one computation.

## Weekly Structure

- Weekly load, %-change vs prior week: the primary progression rail is ≤~10%/week (deliberate smaller steps like +6% are fine and are not "under-shooting").
- Foster monotony = mean(daily load) ÷ SD(daily load), counting rest days as 0. Strain = weekly load × monotony.
- Monotony >~2.0 combined with high weekly load = illness-pattern red flag — the classic signature is several flat peak-load weeks with no rest-day variance. One true rest day per week is what keeps monotony down; flag any plan or executed week without one.

## CTL / ATL / TSB (Performance Management)

- Daily EWMA of the chosen daily load: `today = load × (2/(N+1)) + yesterday × (1 − 2/(N+1))`; CTL N=42, ATL N=7 (a 5-day ATL may fit a younger athlete — calibrate against how the selected recovery series actually tracks). TSB = CTL_yesterday − ATL_yesterday.
- Guardrail: CTL ramp ≤~5-7 points/week. Interpretation: TSB strongly negative = deep fatigue; mildly negative = productive training; positive = fresh (taper territory).
- Needs ~6+ weeks of history to mean anything; say so when the window is short.

## ACWR — Demoted To Descriptive

- Definition kept for continuity: acute 7-day ÷ chronic 28-day load; 0.8-1.3 band, spikes >1.5 avoided. EWMA variant preferred over rolling averages if computed.
- Status: ACWR has been substantially discredited as an injury PREDICTOR (mathematical coupling, sweet-spot binning artifacts, low sensitivity — Impellizzeri et al. 2020). Use it only as a loose description of load progression. Never state or imply "ACWR X means you will/won't get injured"; the real rails are absolute weekly load, %-change, CTL ramp, monotony, and the recovery gate.
