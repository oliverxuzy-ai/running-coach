# Strava Adapter

Match normalized semantic aliases; common basenames include `get_athlete_profile`, `get_all_activities`, `get_activity_details`, `get_activity_laps`, and `get_activity_streams` (some clients expose hyphens instead of underscores).

## Capability map

- `identity.read`: athlete profile or connection check.
- `activity.list`: activities for the requested date window; page until complete. Treat its localized date and moving duration as coarse list fields, not canonical timestamps/durations.
- `activity.summary`: details for distance, pace, HR, power, elevation, calories, and gear.
- `activity.laps`: activity laps; lap 1 `start_date_local` is the authoritative local start when the summary renders the wrong timezone.
- `activity.streams.hr|pace|power|location`: activity streams, only for keys the account actually returns.

When Strava is the selected activity primary, run an account-level capability probe during onboarding for cadence, device power, and location. Do not fetch Strava activities for this probe when another provider is primary. Keep per-activity availability separate: a normally supported stream can still be absent or return 404 for one run.

When Strava is the activity primary, fetch laps for each activity being
normalized. Use lap 1 raw `start_date` for UTC. The pinned package exposes
`start_date_local` through a Z-suffixed datetime schema even though it is a
local wall clock; rebuild it with the activity's recorded timezone via
`normalize_primary_activities.normalize_strava_timestamps` (including the IANA
zone's DST offset). Sum raw lap `elapsed_time` for `elapsed_s` and lap
`moving_time` for `moving_s`. If complete raw laps/timezone are unavailable,
leave those canonical fields missing. Do not reparse a localized display
string from `get_all_activities` or `get_activity_details`.

## Primary-activity normalizer mapping

When Strava is `activity_primary`, map each running record passed to
`scripts/normalize_primary_activities.py`:

- `provider="strava"`; stringify the activity ID as `source_id`.
- Preserve `sport_type` (falling back to `type`) as `sport_subtype`. Map only
  Strava `Run`, `TrailRun`, and `VirtualRun` to `sport_family="running"`; do
  not guess another sport.
- Map `VirtualRun` or verified `trainer=true` to `environment="indoor"`.
  Map `TrailRun` to `outdoor`; map `Run` to `outdoor` only with location/GPS
  evidence, otherwise use `unknown`.
- Use the hydrated lap-derived raw UTC/local timestamps and like-for-like
  elapsed/moving sums described above. Map numeric activity/lap distance to
  metres, numeric average HR to bpm, the recorded timezone, and device name
  when exposed; never reparse the formatter's localized `Date:` line.
- Record the lap-derived UTC/local/elapsed/moving fields as `activity.laps` in
  `capability_provenance`; keep summary, stream, location, and gear fields tied
  to their actual semantic capability.

Keep unavailable values as JSON `null`. The normalizer rejects display
timestamps, unknown fields, a record from the wrong primary, and duplicate
Strava source IDs.

## Interpretation boundary

- When Strava is the user-selected activity primary, Strava is the authority
  for every live activity returned through this adapter. Do not query Garmin
  or WHOOP activities to fill a missing Strava field.
- If Strava activity access is unavailable, retain
  `activity_primary="strava"`, clear `activity_discovery`, and report the
  outage until the user explicitly selects another primary.
- Streams can 404; fall back to laps/summary and state which analysis was lost.
- Low-resolution location is sufficient for weather lookup.
- Lap markers can undercount repetitions; verify reps from a verified HR stream when available.
- Indoor/treadmill pace and distance remain unreliable under the existing coaching guardrail.
