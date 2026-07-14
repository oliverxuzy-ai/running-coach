# Margin / Relative Intensity (LSD And Weekly Reviews Only)

Heart-rate and capacity context live in `athlete/profile.md`; numerical hard-session pace prescriptions live in `athlete/pace-state.json`. Treat profile, plan, and retro values as dated snapshots.

Compute this read only when analyzing an LSD or compiling a weekly review. Daily easy-run and single-interval reports stay on zone discipline (HR caps, drift) and skip it. Outdoor GPS runs only — treadmill pace is not trustworthy.

- Relative intensity = steady-segment cruise speed ÷ current threshold speed (speeds in m/s, or inverted pace ratio). Use the steady cruise segment, not the whole-run average.
- Threshold speed: fetch the matching active validated threshold prescription for the run's surface from `athlete/pace-state.json` at analysis time (see Threshold Anchors in `heart-rate-zones.md`). If none exists, omit the numerical relative-intensity calculation; do not substitute a provisional candidate, another surface, or a remembered snapshot.
- Bands:
  - ≤ ~78%: stable Z2 cruise band — low steady HR, minimal drift.
  - ~80–85%: grey zone — sustainable but accumulating; expect visible HR drift and decoupling over 60–90 min.
  - \> ~85%: effectively sub-threshold work, no longer an LSD cruise.
- Margin buys two separate things; report them separately: (1) a lower steady HR at a given pace, and (2) drift resistance across 60–90 min. Decoupling % is the empirical readout of (2) — computation in `derived-metrics.md`.
- Relative intensity is the main knob, not a precise dial. Heat, acute fatigue (position within the training week), and sleep shift drift at the same relative intensity — name them when they apply.
- Worked example (illustrative; the anchors move — reuse the method, never these numbers): an LSD cruised at ~7:00/km against a ~5:30 threshold = 78.6% → ~0.3% decoupling, locked HR. Another cruised 7:31 against a 5:50 anchor = 77.6% → ~2.5% (evening heat plus late-week fatigue). A hypothetical faster cruise (~7:08) vs the same 5:50 anchor = 81.8% → grey zone, drift expected.
- Weekly-review use: check the easy/LSD cruise is holding at or below ~78% as the threshold anchor moves. A rising threshold should show up as faster cruising at unchanged relative intensity — not as creeping relative intensity at unchanged cruise pace.
