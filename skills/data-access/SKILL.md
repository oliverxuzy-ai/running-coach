---
name: data-access
description: Resolve, probe, and route live running data from one selected Garmin or Strava activity primary plus an independent Garmin or WHOOP recovery primary, without changing coaching decisions. Use whenever another running-coach skill needs activity history/details/laps/streams, recovery RHR/HRV/sleep, fitness metrics, provider health, activity normalization, or source provenance.
---

# Data Access

Provide the infrastructure boundary between MCP tools and the coaching skills. Return canonical facts with provenance and caveats; never interpret those facts into a training verdict or plan.

## Workflow

1. Read `<workspace>/athlete/data-sources.json` and validate it with `scripts/validate_state.py`. Treat `routing.enabled_providers` as the workspace consent boundary: never probe or fetch athlete data from another globally registered provider. If the file is absent or from a legacy workspace, ask which discovered providers to enable, then create the typed state before fetching athlete data.
2. Read `references/provider-contract.md` for discovery states, single-primary routing, canonical records, and recovery-series isolation.
3. Load only the adapters needed for providers that are currently discoverable:
   - Garmin: `references/garmin.md`
   - Strava: `references/strava.md`
   - WHOOP recovery/sleep only: `references/whoop.md`. Its legacy workout/activity
     association instructions are frozen and inactive in single-primary mode;
     never use them to query or construct live activities.
4. Resolve semantic capabilities rather than a full MCP tool name. Server aliases and host-added prefixes vary between Claude Code and Codex.
5. Use only cheap, read-only probes until a provider is verified. A tool being listed means `discovered`, not `healthy`; inspect returned content because some servers return an error string as a successful tool response.
6. When `routing.activity_primary` is non-null, fetch activities only from that Garmin or Strava provider. Require `routing.activity_discovery` to be exactly that one provider only while it is `healthy` or `degraded` with verified `activity.list`; otherwise return an explicit degraded result without using another enabled provider. Normalize primary-provider records with `scripts/normalize_primary_activities.py INPUT --state <workspace>/athlete/data-sources.json`; the helper validates the state, derives the sole usable primary, and rejects mismatched or outage-state records before assigning provider-scoped stable UUID5 IDs and provenance. Do not read or create an activity index.
7. Return the requested canonical records plus `sources_used`, `missing_capabilities`, `ambiguous_matches`, and `provider_errors` to the calling skill.

## State updates

During `coach-init`, write the user's enabled-provider choice, one explicit activity primary, full probe result, and independent recovery-primary choice to `athlete/data-sources.json`. If any enabled Garmin/Strava source is usable, validation requires exactly one activity primary; `null` is permitted only when none is usable. On later calls, update only explicit provider choices, observed health/capability changes, routing derived from them, and the probe timestamp. A failed activity primary stays selected while `activity_discovery` becomes empty; a failed recovery primary and its existing metric definitions also stay selected. Change either primary only when the user explicitly chooses another one. Never write credentials, tokens, raw tool names, or absolute executable paths.

For every update to an existing state, write a separate candidate and validate
it against the last accepted file before replacing anything:

```bash
python3 <plugin>/skills/data-access/scripts/validate_state.py CANDIDATE \
  --previous <workspace>/athlete/data-sources.json
```

Normal health/capability updates use no authorization flag. Add
`--allow-activity-primary-change` or `--allow-recovery-primary-change` only in
the same interaction where the user explicitly chose that change. Even then,
a newly selected non-null primary must already be usable. This transition
check prevents an outage from being disguised as a valid fallback snapshot.

Count weekly volume, sessions, and load from normalized records supplied by the one activity primary. An enabled non-primary provider may not supply activities or fill missing activity fields. Stable IDs are deterministic from the provider scope plus source ID and require no persistent index.

## Guardrails

- Read-only access only. Do not upload, schedule, rename, or delete workouts or mutate health data.
- `activity_primary` is Garmin, Strava, or null only when no enabled activity source is usable; `recovery_primary` is independently Garmin, WHOOP, or null. A WHOOP-only workspace uses imports/manual values for activity history.
- WHOOP is recovery-only in this contract. Ignore any legacy WHOOP adapter text
  that describes workout discovery, cross-provider association, or WHOOP-only
  canonical activities; it cannot override `activity_primary`.
- Never silently fail over activity providers. Report the primary outage and leave `activity_discovery` empty until that same primary verifies again or the user explicitly switches it.
- A recovery series has exactly one device/provider baseline. Do not average, splice, or silently fill Garmin and WHOOP HRV/RHR/sleep across days.
- Do not feed Garmin Training Readiness, WHOOP Recovery %, or another proprietary composite into the readiness gate. Return raw RHR, HRV, and sleep for the unchanged coaching method.
- WHOOP calls are serial. Garmin and Strava calls may use bounded parallelism, but avoid high-volume streams until they are needed.
- Imports and manual values are cold-start/backfill inputs, not a substitute for a missing live day.
- If capability is missing, return the gap. Never manufacture streams, locations, laps, recovery values, or confidence.
