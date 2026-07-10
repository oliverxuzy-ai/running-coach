# Weather Context For Outdoor Runs

Current values live in the workspace file `athlete/profile.md`; treat every number there as a dated snapshot and check its effective date.

## When To Pull Weather

- Cross-run comparisons: pace, HR, EF, or decoupling across dates or seasons.
- Unexplained HR elevation, drift, or pace fade on an outdoor run.
- Judging heat-related execution: departure-time choice, HR-cap discipline, LSD timing.

Never explain a pace or HR gap with seasonal guesses ("July is hot, March was cool"). Query the actual hours. A common failure mode is seasonal guessing that assumes a large heat tax (e.g. 10-20 s/km) across two dates when the real hourly data shows only a few °C of apparent-temperature difference and a much smaller tax (~5-10 s/km) — for instance a cooling evening with a sea/bay breeze vs a sunny late-morning start. Query the hours before attributing a gap to heat.

## Step 1: Run Time Window

- Get `start_date_local` and `elapsed_time` from `get-activity-laps` (lap 1).
- Do NOT trust the `Date:` line in `get-activity-details` — its timezone rendering is unreliable (it showed "11:35 AM" for an 18:35 local-time run).
- Window = `start_date_local` to `start_date_local + elapsed_time`, rounded out to whole hours.

## Step 2: Location

- Pull the `latlng` stream with `max_points: 3` (start / mid / end points are enough).
- Use the start point for the weather query. Loops and out-and-backs never span enough distance to matter, and Open-Meteo snaps to a ~0.1° grid cell anyway.
- Different runs may use different routes. Query weather per run's own coordinates, not one shared home location.

## Step 3: Hourly Weather (Open-Meteo, free, no API key)

- Run date older than ~5 days → archive endpoint. Recent days / today → forecast endpoint with `start_date`/`end_date` (archive lags a few days).
- Hourly variables: `temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,cloud_cover,direct_radiation`.
- Always pass the athlete's local timezone (from `athlete/profile.md`) as the `timezone=` parameter so returned hours align with `start_date_local`.

Template (fill LAT/LON from Step 2, TZ with the athlete's local timezone, the DATE from Step 1, and set HOUR_START/HOUR_END to the run window from Step 1; recent run → forecast endpoint, swap host to `archive-api.open-meteo.com/v1/archive` for old dates):

```bash
curl -s "https://api.open-meteo.com/v1/forecast?latitude=LAT&longitude=LON&hourly=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,cloud_cover,direct_radiation&timezone=TZ&start_date=DATE&end_date=DATE" | python3 -c "
import json,sys
d=json.load(sys.stdin)['hourly']
for i,t in enumerate(d['time']):
    if HOUR_START <= int(t[11:13]) <= HOUR_END:  # run window hours
        print(t, d['temperature_2m'][i], d['apparent_temperature'][i],
              d['relative_humidity_2m'][i], d['wind_speed_10m'][i],
              d['cloud_cover'][i], d['direct_radiation'][i])
"
```

## Interpretation

- Compare **apparent temperature** hour by hour across the run windows, not daily highs.
- Trend direction matters: an evening start rides a cooling curve (favorable late in the run); a mid-morning start rides warming air plus rising sun load.
- Wind ≥ ~15 km/h gives meaningful convective cooling at easy paces; `direct_radiation` above ~400 W/m² is real sun load even when air temperature is mild.
- Rough Z2 heat tax: ~0.3-0.6% of pace per °C of apparent temperature above ~15°C (≈ 2-5 s/km per °C at LSD paces). Report it as a range, not a precise correction. High dew point compounds it (evaporation limit) — when dew point is ≥ ~16°C, use the top of the range.
- Equivalent cool-weather pace: when trending EF/pace across seasons, also report `pace − heat tax` as an "equivalent ≤15°C pace" so a hot slow run isn't misread as fitness loss. Apply the same logic to Apple VO2max readings from hot runs (see `data-sources.md`).
- Weather explains only part of a gap. Decompose alongside HR price (`derived-metrics.md`), mid-run pauses, and true fitness; never assign the whole gap to one factor.

## In-Heat Pacing (execution, not analysis)

- In heat, pace targets relax automatically; HR and breathing govern. Breathing is the signal least distorted by heat — "conversational" still means Z2 on a hot day even when pace looks embarrassing.
- Easy/LSD: hold the Z2 HR cap and let pace float; quality: shorten reps or extend recoveries before touching intensity; genuinely oppressive (apparent temp ≥ ~30°C or temp+dew-point clearly extreme): downgrade or move the session rather than "toughing it out".

## Heat Acclimation State (longitudinal)

Heat is not only a confounder to subtract — it is a trackable adaptation:

- State estimate: count runs in the trailing 14 days with ≥45-60 min at apparent temperature ≥ ~22°C. ~5-7 qualifying exposures ≈ mostly acclimated (lower HR at given workload, earlier sweating); near-full adaptation ~10-14 days of regular exposure. Gains (~5-8% at matched conditions) carry over to cool days.
- Decay: ~2.5%/day without exposure (~75% gone in 3 weeks); maintenance needs a qualifying exposure every 2-3 days. Note the state when comparing runs weeks apart.
- Caveat: fully self-paced easy running in heat (slowing to hold Z2) gives only PARTIAL acclimation — core temperature doesn't stay high enough. That is the correct safety default; only prescribe deliberate heat blocks (sustained-effort exposures 1-3 weeks out, never during taper) if a hot goal race demands it.
- Analysis use: an "unexplained" HR spike on a hot run early in summer with few trailing exposures is expected physiology, not under-recovery — check the acclimation state before flagging red lights.
