# Data Sources

## Strava

Use Strava for workout details:

- Activity details: distance, pace, average and max HR, power, cadence, elevation, calories, gear.
- Laps: segment pace, HR, power, and recovery quality.
- Streams: heart rate, velocity, watts, and time for drift, dwell, and stability analysis.

**Account capability probe (run once during coach-init, results → `athlete/quirks.md`):** check whether this athlete's Strava returns cadence streams, device power (`device_watts`), and per-activity `latlng`; record what is and isn't available and analyze only within it. Never promise metrics the account has not demonstrated.

- Treadmill/indoor runs: pace and distance are unreliable (no GPS) — judge intensity by HR/RPE only, set speed by HR, and never trend indoor paces. Some indoor activities lack HR streams entirely — mark them unanalyzable rather than guessing.

Interpretation guardrails:

- Streams can occasionally 404 on individual activities even when the account normally returns them — fall back to laps for that activity and state what analysis was lost.
- For weather lookups, a low-resolution `latlng` stream (a few points) is sufficient; don't pull full-resolution position data just to locate a run.
- Lap keys can undercount interval reps (an 8-rep session showed 6 clean laps). Verify rep count and per-rep quality from the HR stream, not lap markers.
- The `Date:` line in `get-activity-details` renders in an unreliable timezone (it showed "11:35 AM" for an 18:35 local-time run). Use lap 1 `start_date_local` from `get-activity-laps` for the real local start time.
- Gear/shoe mileage: activity details include gear; on request (and in weekly retros when relevant), sum recent mileage per shoe, warn when a pair passes ~500-600 km, and note rotation breadth (all mileage on one pair = mild injury-risk signal).

## Watch VO2max readings

The watch VO2max estimate only updates on sustained outdoor GPS efforts and is suppressed by heat, treadmill sessions, and HR-capped interval days. Rules:

- Treat single readings as noise; trend cool-weather outdoor steady efforts only.
- Discount or annotate readings from hot days (`weather-context.md` heat tax), treadmill runs, and interval-only days when judging the VO2max trend.
- Cross-anchor the trend against EF and threshold-pace trends (`derived-metrics.md`) before declaring a plateau or drop — a flat watch number with rising EF is a measurement artifact, not stagnation.

## Whoop

Use Whoop for sleep and recovery:

- Tools: `mcp__whoop__get_today`, `get_recovery_collection`, `get_sleep_collection`, `get_workout_collection`.
- Metrics: recovery score, HRV RMSSD, RHR, SpO2, skin temperature, sleep duration, sleep stages, sleep efficiency, day strain.
- Check the profile for when the recovery device's history starts; earlier dates have no data.
- Strength sessions log as sport `weightlifting_msk` and return ONLY strain, avg/max HR, calories (kJ), and HR-zone durations. The Whoop app's Strength Trainer detail (movements, sets, reps, weight) is NOT in the public v2 API — `get_workout_by_id` is a raw passthrough with no such fields, so no MCP tool can retrieve it. For per-lift volume/load, ask the user to supply it manually. Strength still carries real strain (a ~50-min upper-body session logs roughly the strain of an easy run) — count it in weekly load/monotony even without the lift detail.
- Prefer raw collections over `get_trend` / `get_weekly_summary` / `compare_periods` — the aggregate tools have produced misleading summaries; when used, spot-check them against the raw collections before quoting.

Call Whoop tools SERIALLY — never batch two Whoop calls in one tool block. The refresh token is single-use and rotates on first use, so parallel calls race: only the first refresh wins, the rest fail with "Failed to refresh token" (see failure mode 4).

If Whoop tools error (all four failure modes are documented and recoverable):

1. Everything returns 404 → the running MCP process is stale (old v1 code in memory). Fix: `/mcp` → reconnect whoop. Do NOT edit package code.
2. Cloudflare error 1010 → missing User-Agent; re-apply the client.js/oauth.js UA patch (package updates wipe it).
3. 400 on refresh → refresh token expired; re-run the OAuth re-auth flow.
4. Some calls succeed, others fail with "Failed to refresh token" / "Re-authentication may be required" (often right after a reconnect that "didn't help") → concurrency race, not a dead token. You fired parallel Whoop calls that fought over the single-use refresh token. Fix: serialize — fire ONE call first to refresh+rotate the token, then the rest one at a time. Reconnect/re-auth do NOT fix this and can mask it.
- Urgent data need while broken: call the Whoop v2 API directly with the on-disk token.

## Data Quirks

- Whoop HRV is RMSSD. Apple HRV is SDNN. Compare each device only against its own history — never as absolute values across devices.
- RHR can be compared more directly across Whoop and Apple when values align.
- Whoop `get_today` may return the most recent nap in the sleep field. Always use `get_sleep_collection` and choose `nap:false` for the main overnight sleep before reporting sleep performance.
- Whoop Recovery % is a proprietary composite — usable as a glance, but decisions run on raw RMSSD/RHR/sleep vs their own baselines (canonical gate in `overtraining.md`).
- Two "HR Recovery" series exist with unresolved definitions (per-session raw vs smoothed) — see `overtraining.md` Autonomic Trend Methods; never mix them.

## Import files (cold start / backfill only)

For a cold start or historical backfill, the athlete drops FIT / Apple Health `export.xml` / CSV files into `athlete/imports/`; `parse_imports.py` normalizes them into `baseline-history.json`. Daily analysis always runs on live MCP data (Strava/Whoop), never on stale imports.
