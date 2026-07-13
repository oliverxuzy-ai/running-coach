# WHOOP Adapter

Match normalized basenames such as `get_profile`, `get_today`, `get_recovery_collection`, `get_sleep_collection`, `get_workout_collection`, and `get_workout_by_id`. Do not require a full `mcp__whoop__...` name.

## Capability map

- `identity.read`: `get_profile` or another cheap profile/today probe.
- `recovery.rhr|hrv`: recovery collection; retain WHOOP RMSSD and its own history/baseline.
- `recovery.sleep`: sleep collection; select the main record with `nap:false` rather than trusting the sleep object in `get_today`.
- `activity.list|summary`: workout collection, used mainly for strain and recovery context.

Associate a recovery with its main sleep by `Recovery.sleep_id -> Sleep.id`,
require `nap:false`, and derive `recovery_date_local` from the sleep end/wake
timestamp plus its `timezone_offset`. Do not use recovery `created_at`, response
order, or the current host timezone as the recovery day. If the linked sleep or
timezone is missing, return the gap/ambiguity instead of guessing a date.

For a scored linked pair, map `Recovery.score.resting_heart_rate` to `rhr_bpm`
and `Recovery.score.hrv_rmssd_milli` to `hrv_ms` with definition `RMSSD`.
Compute `sleep_duration_s` as
`(total_light_sleep_time_milli + total_slow_wave_sleep_time_milli + total_rem_sleep_time_milli) / 1000`
from `Sleep.score.stage_summary`; do not report in-bed or awake time as sleep.
If the record is not `SCORED` or a component is absent, return the affected
canonical field as missing rather than deriving it from a composite score.

WHOOP workout copies are supplemental when a matching Garmin/Strava activity exists. Do not count their distance, duration, session count, or weekly load twice.
Use the provider contract's WHOOP association rule when there is no exact
external/origin ID. A WHOOP-only workout may be canonical only when there is no
plausible Garmin/Strava candidate; otherwise keep it unresolved and out of
totals until disambiguated.

Strength workouts may expose strain, HR, calories, and HR-zone duration without movements/sets/reps/weight. Ask the user for lift detail when needed; do not infer it.

Prefer raw collections. If an aggregate trend/summary tool is used, spot-check it against raw records before quoting it.

## Serialization and recovery

Call WHOOP tools one at a time. Its single-use refresh token rotates during refresh, so parallel calls can race.

1. All calls return 404: reconnect/restart the WHOOP MCP process in the active host.
2. Cloudflare 1010: follow the upstream MCP package's current User-Agent guidance.
3. HTTP 400 during refresh: re-run OAuth authorization.
4. Some calls succeed and later calls report refresh failure: treat parallel refresh as the first suspect; serialize before reauthorizing.

Never read or call an on-disk token directly as an emergency fallback. Keep credentials outside prompts, this repo, and the athlete workspace.

WHOOP Recovery % is context only. Return raw RMSSD, RHR, and sleep to the unchanged readiness gate.
