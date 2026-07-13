# Provider Contract

## Semantic capabilities

Resolve these capabilities independently; no provider is assumed to implement all of them:

- `identity.read`
- `activity.list`, `activity.summary`, `activity.laps`
- `activity.streams.hr`, `activity.streams.pace`, `activity.streams.power`
- `activity.location`, `activity.weather`, `activity.gear`
- `recovery.rhr`, `recovery.hrv`, `recovery.sleep`
- `fitness.vo2max`, `fitness.lactate_threshold`

Capability state is one of `verified`, `advertised`, `missing`, or `error`. Provider state is one of `healthy`, `unauthorized`, `unavailable`, `degraded`, or `not_selected`. `not_selected` means the server may exist globally, but the athlete did not authorize this workspace to probe or use it; all of its capabilities remain `missing`.

`advertised` means a matching tool exists. Promote it to `verified` only after a cheap real call returns usable data. Some capabilities, especially Garmin FIT streams, also need per-activity availability checks.

## Tool discovery

Do not persist or require full host-generated names such as `mcp__garmin__get_activity`. At the start of a session:

1. Strip any MCP/server namespace around the tool basename.
2. Lowercase it and normalize `-` to `_`.
3. Match the normalized basename against the active adapter's aliases.
4. Confirm provider identity from the tool family/server description and a read-only probe.

The server may be aliased (`garmin`, `garmin-local`, or another user choice), and Claude Code/Codex can expose the same basename differently.

## Workspace state

`athlete/data-sources.json` is machine-readable routing state. Use this shape:

The provider map below is abbreviated for readability. The stored file must
contain the full Garmin, Strava, and WHOOP entries and every semantic capability
from `data-sources-template.json`; validate that completed file before use.

```json
{
  "schema_version": 1,
  "probed_at": "ISO-8601 timestamp",
  "providers": {
    "garmin": {
      "state": "healthy",
      "history_start": null,
      "concurrency": "parallel",
      "capabilities": {
        "activity.list": "verified",
        "activity.summary": "verified",
        "activity.laps": "verified",
        "activity.streams.hr": "advertised",
        "activity.streams.pace": "advertised",
        "activity.location": "advertised",
        "recovery.rhr": "verified",
        "recovery.hrv": "verified",
        "recovery.sleep": "verified"
      }
    }
  },
  "routing": {
    "enabled_providers": ["garmin", "strava"],
    "activity_primary": "garmin",
    "activity_discovery": ["garmin"],
    "recovery_primary": "garmin",
    "recovery_metric_definitions": {
      "rhr": "Garmin provider-native daily resting heart rate",
      "hrv": "provider-native/unknown",
      "sleep": "Garmin main sleep duration"
    },
    "recovery_fallback": null
  }
}
```

Include all supported providers so the user can see what was selected and checked. `routing.enabled_providers` is explicit workspace consent, not merely tool discovery: probe and use only providers in that array. Mark a discovered but unselected provider `not_selected`; never infer consent from a global MCP registration. `activity_primary` is either `garmin`, `strava`, or `null`; after probing, `null` is valid only when no enabled Garmin/Strava provider is `healthy` or `degraded` with verified `activity.list`. A non-null primary must be enabled and represents the user's retained choice even during an outage. `activity_discovery` is exactly `[activity_primary]` only while that provider is usable by the rule above; otherwise it is `[]` and activity access is explicitly degraded. Summary, lap, and stream gaps limit detail but do not disable a verified activity list. No other enabled provider may be queried for activities. Omit secrets, account identifiers, executable paths, and full MCP tool names. Validate this file with `scripts/validate_state.py` before use.

`recovery_primary` is independent of the activity choice and is either
`garmin`, `whoop`, or `null`. Strava is activity-only for routing purposes. A
workspace with only WHOOP enabled has no live activity primary and uses
imports/manual activity history instead.

`recovery_metric_definitions` records RHR, HRV, and sleep definitions
independently. While the recovery primary is usable, a definition is non-null
exactly when its corresponding raw capability is verified. If that retained
primary later becomes unavailable, unauthorized, or has no currently verified
recovery capability, preserve its existing non-empty definitions instead of
erasing baseline identity. Never populate a missing definition from another
provider.

### State transitions

Snapshot validation proves that one file is internally consistent. Updates to
an existing workspace additionally require transition validation against its
last accepted file:

```bash
python3 <plugin>/skills/data-access/scripts/validate_state.py CANDIDATE \
  --previous <workspace>/athlete/data-sources.json
```

By default, this rejects any activity- or recovery-primary change. Use
`--allow-activity-primary-change` or `--allow-recovery-primary-change` only
after the user explicitly makes that corresponding choice. The newly selected
provider must already have usable verified domain capability. An unchanged
recovery primary that is currently unusable must retain its metric definitions
unchanged. Initial state creation has no previous file and uses ordinary
snapshot validation.

## Activity routing

When any enabled activity source is usable, the user explicitly chooses one
live `activity_primary`: Garmin or Strava. During initial onboarding, if there
is no usable enabled activity source and no prior choice, the primary is
`null` and import/manual history is used instead. A later outage never clears
an existing choice; retain it under the failure rule below.
Fetch activity lists, summaries, laps, streams, location, weather, and gear
only from that provider. An enabled non-primary provider is never an activity
fallback or a field-supplement source. A primary outage is reported; it does
not silently switch routing or erase the user's choice: retain
`activity_primary`, set `activity_discovery` to `[]`, and return the failure.
Changing primary requires an explicit user choice followed by validation and
a transition-validated state update.

Normalize primary-provider adapter output into the deterministic helper input
and run `scripts/normalize_primary_activities.py` before totals:

```json
{
  "records": [{
    "provider": "garmin",
    "source_id": "provider activity id",
    "sport_family": "running",
    "sport_subtype": "road_running",
    "environment": "outdoor",
    "start_utc": "2026-07-13T14:00:00Z",
    "start_local": "2026-07-13T07:00:00-07:00",
    "timezone": "-07:00",
    "elapsed_s": 3600,
    "moving_s": 3500,
    "distance_m": 10000,
    "avg_hr_bpm": 150,
    "device": "provider-native device label",
    "capability_provenance": {
      "start_utc": "activity.summary",
      "avg_hr_bpm": "activity.streams.hr"
    }
  }]
}
```

Adapters map their documented raw fields into this record; they must not pass display strings as `start_utc`. `start_utc`, `start_local`, and `timezone` must describe one instant and are selected as one provider bundle rather than filled independently. `capability_provenance` identifies the semantic capability that produced any non-default field; Strava lap timing defaults to `activity.laps`, while other fields default to `activity.summary`. The helper derives the sole usable primary from validated workspace state, accepts only matching records, rejects unknown fields/types, and returns capability-accurate provenance. It does not read or write an activity index.

```bash
python3 <plugin>/skills/data-access/scripts/normalize_primary_activities.py \
  normalized-activities.json \
  --state <workspace>/athlete/data-sources.json \
  --output canonical-activities.json
```

The CLI derives the primary from validated workspace state and refuses to run
when that primary is currently unusable or the input provider does not match.

- The chosen primary is the authority for every live activity record.
- Preserve the provider's source ID and the semantic capability behind every
  normalized field.
- Do not query Garmin activities when Strava is primary, or Strava activities
  when Garmin is primary, even when the other provider is enabled.
- Do not query WHOOP workouts as activity history. WHOOP may independently be
  the selected recovery primary.
- If the primary lacks a field or capability, return it as missing rather than
  filling it from another provider.

## Canonical activity

Return at least:

```json
{
  "canonical_id": "stable provider-scoped UUID5",
  "authority": "garmin",
  "authority_reason": "selected_activity_primary",
  "source_ids": {"garmin": "id"},
  "sport_family": "running",
  "sport_subtype": "road_running",
  "environment": "outdoor",
  "start_utc": "ISO-8601",
  "start_local": "ISO-8601",
  "timezone": "IANA timezone or recorded offset",
  "elapsed_s": 3600,
  "moving_s": null,
  "distance_m": 10000,
  "avg_hr_bpm": null,
  "device": null,
  "field_provenance": {"distance_m": "garmin", "environment": "garmin"},
  "field_capabilities": {"distance_m": "activity.summary", "environment": "activity.summary"},
  "missing_fields": ["moving_s", "avg_hr_bpm"]
}
```

Normalize units only; retain raw provider IDs and values long enough to audit the conversion. Derive `canonical_id` deterministically as a UUID5 from the exact primary-provider scope and `source_id`. The same provider record therefore keeps the same ID without a cache; selecting a different primary intentionally creates a different ID namespace.

Normalize `environment` to `outdoor`, `indoor`, or `unknown` from the
primary's activity type/GPS evidence, and retain the provider-native subtype.
Always set `authority` to the selected activity primary and
`authority_reason` to `selected_activity_primary`.

Unavailable canonical fields are JSON `null` and appear in `missing_fields`.
Do not deduplicate across providers because only one provider supplies live
activities. If the primary itself returns the same source ID twice in one
response, reject the duplicate as malformed rather than summing it twice.

## Recovery routing

Choose one `recovery_primary` (`garmin` or `whoop`) during onboarding. Prefer the user's choice; otherwise recommend the provider with the most continuous verified history. This choice is independent of `activity_primary`; Strava is not a recovery primary.

- Compare each provider only with its own rolling baseline and metric definition.
- A missing primary-provider day remains missing. Do not silently fill it from another device.
- If the selected recovery primary becomes unavailable, unauthorized, or temporarily lacks verified recovery capabilities, retain the selection and its established metric definitions, report degraded recovery access, and do not query a replacement.
- Switching primary provider requires an explicit choice and a new baseline window.
- Record the provider and exact HRV definition when known. If the server does not identify it, use `provider-native/unknown` and prohibit cross-device absolute comparison.
- Proprietary readiness/recovery scores are context only; canonical recovery inputs are raw RHR, HRV, and sleep.

## Canonical recovery record

Return one record per local recovery day from the selected primary:

```json
{
  "recovery_date_local": "YYYY-MM-DD",
  "provider": "whoop",
  "rhr_bpm": 52,
  "rhr_definition": "WHOOP recovery resting heart rate",
  "hrv_ms": 48.3,
  "hrv_definition": "RMSSD",
  "sleep_duration_s": 27000,
  "sleep_start_local": "ISO-8601 with offset",
  "sleep_end_local": "ISO-8601 with offset",
  "timezone": "recorded offset or IANA timezone",
  "field_provenance": {
    "rhr_bpm": "whoop:recovery",
    "hrv_ms": "whoop:recovery",
    "sleep_duration_s": "whoop:sleep"
  },
  "missing": []
}
```

Use JSON `null` for a missing measurement and list its field name in
`missing`; do not omit it or substitute a weekly average, provider baseline,
composite recovery/readiness score, or another provider. The provider adapter
defines the business-date association. Preserve enough timestamp/offset
provenance to audit `recovery_date_local`.

## Failure classification

- `unavailable`: no matching server/tools or the process cannot start.
- `unauthorized`: auth/token/login failure.
- `degraded`: provider responds but a requested capability or coverage window is incomplete.
- `transient`: timeout/rate limit/one-off endpoint failure; keep the provider state and mark the call error.
- `no_data`: valid empty response for the requested date/window; do not treat it as auth success for all capabilities.

A single valid `no_data` day does not change a healthy provider to `degraded`.
Use `degraded` when a capability repeatedly fails or the requested coverage
window is materially incomplete, and describe the affected capability/window.

## Result envelope

Return this structure to the calling coaching skill. Arrays may be empty, but
do not omit them:

```json
{
  "records": [],
  "sources_used": [
    {
      "provider": "garmin",
      "capability": "activity.summary",
      "source_id": "provider-id",
      "fields": ["distance_m", "elapsed_s"]
    }
  ],
  "missing_capabilities": [
    {"provider": "garmin", "capability": "activity.streams.hr", "reason": "missing"}
  ],
  "ambiguous_matches": [],
  "provider_errors": [
    {
      "provider": "garmin",
      "capability": "recovery.hrv",
      "classification": "no_data",
      "window": {"start": "ISO-8601", "end": "ISO-8601"},
      "message": "valid response contained no record"
    }
  ]
}
```

`ambiguous_matches` remains in the envelope for interface compatibility but is
normally empty because the single-primary path performs no cross-provider
matching. Duplicate source IDs are malformed input and produce an error rather
than an ambiguous merge.

Keep error messages concise and scrub account identifiers, tokens, raw tool
names, executable paths, and provider response bodies that may contain PII.

Return failures to the calling skill and follow that skill's existing missing-data behavior. Provider failure never authorizes invented values.
