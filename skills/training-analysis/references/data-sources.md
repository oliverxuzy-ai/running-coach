# Data Sources

All live data access goes through the `data-access` skill. Read `athlete/data-sources.json` before fetching, resolve semantic capabilities rather than host-specific MCP names, and consume normalized activities only from the explicit Garmin-or-Strava activity primary.

Detailed infrastructure contracts live in:

- `data-access/references/provider-contract.md` — discovery states, single-primary routing, canonical records, and recovery-series isolation.
- `data-access/references/garmin.md` — Garmin tool mapping and FIT/recovery availability.
- `data-access/references/strava.md` — Strava details/laps/streams and account quirks.
- `data-access/references/whoop.md` — WHOOP recovery/sleep, serial calls, and
  failure playbook. Its legacy workout/activity sections are inactive under the
  single-primary contract.

## Activity facts

Use the selected activity primary for distance, duration, pace, HR, elevation, and gear. Pull its laps and streams only from verified capabilities, and keep provider plus capability provenance visible for every normalized field. A missing field stays missing; another enabled provider may not fill it.

- Garmin original FIT can expose per-record HR, speed, power, cadence, temperature, and location, but capability is per activity/device and must be probed on a real run.
- Strava streams may 404 on one activity even when normally supported; fall back to laps/summary and name what was lost.
- Lap markers can undercount repetitions. Verify from a verified HR stream when available.
- Local start time must come from a reliable local timestamp/offset, not a summary field known to render in the wrong timezone.
- Treadmill/indoor pace and distance are unreliable; judge by HR/RPE and never trend indoor paces.
- Gear/shoe mileage: use normalized activities from the selected primary. Warn near ~500-600 km and note rotation breadth when relevant; all mileage on one pair remains a mild injury-risk signal.
- When the activity primary is unavailable, retain the user's selection, report the data gap, and do not query another enabled provider. Switching primary requires the user's explicit choice.

## Recovery facts

The workspace chooses exactly one recovery primary. Garmin and WHOOP each keep their own HRV/RHR/sleep history, sampling method, and rolling baseline. A missing day remains missing; do not silently fill or average across devices.

If that recovery primary becomes unavailable, unauthorized, or temporarily
loses verified recovery capabilities, retain both the selection and its
established metric definitions. Report the recovery gap and use the existing
subjective-only behavior; never query or promote the other provider as a
replacement.

- WHOOP HRV is RMSSD; its main overnight sleep must be selected from the sleep collection with `nap:false`.
- Garmin HRV retains the metric definition returned by the MCP/provider. If it is not identified, record `provider-native/unknown` and prohibit absolute cross-device comparison.
- Garmin daily RHR uses the one adapter-defined `WELLNESS_RESTING_HEART_RATE` series; nightly HRV uses MCP field `last_night_avg_hrv_ms`. Missing nightly values remain missing, never weekly-average substitutes.
- WHOOP recovery dates come from the linked main sleep's wake timestamp/offset, not recovery creation time or response order.
- RHR may be cross-checked across devices when values align, but the gate still uses one continuous primary series.
- WHOOP Recovery % and Garmin Training Readiness are secondary context, never gate inputs.
- Two HR-recovery series with unresolved definitions (per-session raw vs smoothed) remain separate; never mix them.

## Watch VO2max readings

The watch VO2max estimate only updates on supported sustained outdoor GPS efforts and can be affected by heat, treadmill sessions, and HR-capped interval days.

- Treat single readings as noise; trend cool-weather outdoor steady efforts only.
- Discount or annotate readings from hot days, treadmill runs, and interval-only days when judging the trend.
- Cross-anchor the trend against EF and threshold-pace trends before declaring a plateau or drop; a flat watch number with rising EF is a measurement artifact, not stagnation.

## Import files

For cold start or historical backfill, the athlete may drop FIT, Apple Health `export.xml`, or CSV files into `athlete/imports/`; `parse_imports.py` normalizes them into `baseline-history.json`. Imports/manual values never silently replace a missing live day and are not queried as if they were a live MCP provider.
