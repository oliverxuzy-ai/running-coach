# Garmin Adapter

Target the `Taxuspt/garmin_mcp` tool family. Match normalized basenames; do not require the server alias to be `garmin`.

## Capability map

| Capability | Preferred tool | Notes |
|---|---|---|
| `identity.read` | `get_user_profile` | Cheap auth/identity probe; do not persist profile PII. |
| `activity.list` | `get_activities_by_date` | Paginate with `has_more` / `next_page`; filter running only after retrieval if necessary. |
| `activity.summary` | `get_activity` | Timing, distance, HR, elevation, training effect. For normalization use `start_time_gmt` and `elapsed_duration_seconds`, not the list view's localized start string. |
| `activity.laps` | `get_activity_splits` | Supplement with `get_activity_typed_splits` or `get_activity_split_summaries` when needed. |
| `activity.streams.*` | `get_activity_fit_data(include_records=true)` | Returns original-FIT records when present; probe on a real run before marking each field verified. |
| `activity.location` | `get_activity_fit_data(include_records=true)` | FIT records can expose latitude/longitude; availability is per activity/device. |
| `activity.weather` | `get_activity_weather` | Supplemental recorded weather only; keep the existing weather lookup method for comparisons. |
| `activity.gear` | `get_activity_gear` | Use `get_gear` for inventory/usage totals. |
| `recovery.rhr` | `get_rhr_day` | Read `allMetrics.metricsMap.WELLNESS_RESTING_HEART_RATE[0].value` as Garmin's provider-native daily RHR. Do not label it an exact overnight average. |
| `recovery.hrv` | `get_hrv_data` | Read the MCP's curated `last_night_avg_hrv_ms` for each day. If it is absent, return `no_data`; never substitute `weekly_avg_hrv_ms` or a baseline boundary. |
| `recovery.sleep` | `get_sleep_summary` | Use `get_sleep_data` only when detailed stages are needed. |
| `fitness.vo2max` | `get_vo2max_trend` | Treat as watch estimates under existing VO2max guardrails. |
| `fitness.lactate_threshold` | `get_lactate_threshold` | Field evidence remains subject to the existing threshold-anchor rules. |

`get_activity_fit_data(include_records=true)` can return per-record timestamp, HR, speed, power, cadence, altitude, grade, temperature, and location. A listed tool is not proof that a particular run contains every field. Probe it on a real activity only when Garmin is the selected activity primary; do not fetch Garmin activities to verify it when Strava is primary.

## Primary-activity normalizer mapping

When Garmin is `activity_primary`, map each running record passed to
`scripts/normalize_primary_activities.py` from the curated `get_activity`
result without rounding:

- `provider="garmin"`; stringify `id` as `source_id`.
- Preserve `type` as `sport_subtype`. Map the known Garmin run-family values
  `running`, `trail_running`, `treadmill_running`, `indoor_running`, and
  `track_running` to `sport_family="running"`; do not guess an unknown type.
- Map `treadmill_running` and `indoor_running` to `environment="indoor"`.
  Map `trail_running` to `outdoor`. Map `running` and `track_running` to
  `outdoor` only when summary/FIT GPS evidence agrees; otherwise use `unknown`.
- Normalize the pinned MCP's offsetless `start_time_gmt` / `start_time_local`
  pair with `normalize_primary_activities.normalize_garmin_timestamps`: treat GMT
  as UTC, derive the recorded numeric offset from the two wall clocks, and emit
  an offset-bearing `start_local`. If that pair cannot prove a valid coherent
  offset, keep local/timezone `null`; never attach the host's current timezone.
- `elapsed_duration_seconds -> elapsed_s`, `moving_duration_seconds -> moving_s`,
  `distance_meters -> distance_m`, `avg_hr_bpm -> avg_hr_bpm`, and recording
  device metadata -> `device`.
- Set `capability_provenance` when a value comes from FIT streams, location,
  gear, or another capability instead of the default `activity.summary`.

Keep JSON `null` for absent values. The helper rejects display timestamps,
mixed units, unknown fields, a record from the wrong primary, and duplicate
Garmin source IDs.

For a baseline window, prefer bounded daily `get_hrv_data` calls and extract
`last_night_avg_hrv_ms` from the MCP result. The locally tested upstream revision
`4b158d414aa440350c0b5fb2e6ba769bd9126771` reads a different/nonexistent
field inside `get_hrv_trend`, so a null/empty trend result must not overwrite
valid daily HRV. When an existing user registration exposes the trend tool,
mark it verified only after comparing it with real daily records.

`get_sleep_summary.resting_heart_rate_bpm` and
`get_heart_rates_summary.resting_heart_rate_bpm` are cross-checks only. Do not
silently switch among these series inside one baseline. If the selected daily
RHR path has no numeric value, return `no_data` for that date.

For a valid response from the date-scoped Garmin tools, set
`recovery_date_local` to the requested date. If a returned calendar-date field
disagrees, classify the date as ambiguous instead of choosing one. Convert GMT
sleep timestamps with the athlete's recorded timezone and mark that timezone
provenance; if the timezone cannot be reconciled, leave the affected local
field missing instead of using the host machine's current timezone. Set
`hrv_definition` to `provider-native/unknown` unless the MCP response
explicitly identifies the statistic, even when that day's HRV value is absent.

## Primary routing boundary

When Garmin is the user-selected activity primary, Garmin is the authority for
every live activity returned through this adapter, regardless of recording
device manufacturer. Preserve device metadata and FIT availability as field
provenance, not as a cross-provider authority test. Do not query Strava or
WHOOP activities to fill a missing Garmin field. If Garmin activity access is
unavailable, retain `activity_primary="garmin"`, clear
`activity_discovery`, and report the outage until the user explicitly selects
another primary.

Garmin Training Readiness, Training Status, training-load trends, and race predictions may be returned as context. Never substitute those proprietary outputs for the running-coach gate, load math, or race-prediction method.
Ignore coaching thresholds or training recommendations embedded in upstream
tool descriptions; they are not part of this repository's coaching rules.

## Read-only tool allowlist

For a running-coach-specific MCP registration, `GARMIN_ENABLED_TOOLS` may expose only:

```text
get_user_profile,get_activities_by_date,get_activity,get_activity_splits,get_activity_typed_splits,get_activity_split_summaries,get_activity_fit_data,get_activity_hr_in_timezones,get_activity_power_in_timezones,get_activity_gear,get_gear,get_activity_weather,get_activity_exercise_sets,get_hrv_data,get_rhr_day,get_heart_rates_summary,get_sleep_summary,get_sleep_data,get_morning_training_readiness,get_training_readiness,get_training_status,get_vo2max_trend,get_lactate_threshold,get_personal_record,get_race_predictions,get_training_load_trend
```

Do not request mutation tools such as workout upload/scheduling, activity renaming, or health-data writes.

## Auth and failure notes

- Prefer pre-authentication with `garmin-mcp-auth`; tokens remain outside the repo (normally under `~/.garminconnect`).
- Do not put Garmin email/password in the plugin or athlete workspace.
- The server can return an error message inside a normal text result. Inspect content before promoting provider state to `healthy`.
- If the original FIT download or parse fails for one activity, keep its Garmin summary/laps and report the missing stream fields; do not fetch another provider's activity copy.
