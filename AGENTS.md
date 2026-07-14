# Running Coach Repository

This repository is the dual-host plugin source, not an athlete training workspace. Never store personal training data, credentials, tokens, generated plans, or athlete profiles here.

## Architecture

- Claude Code host adapter: `.claude-plugin/` and `commands/`.
- Codex host adapter: `.codex-plugin/plugin.json`.
- Shared runtime: `skills/`; never duplicate it under `.agents/skills` or `.codex/skills`.
- Provider infrastructure: `skills/data-access/`. It owns Garmin/Strava/WHOOP discovery, one explicitly selected Garmin-or-Strava activity route, provenance, normalization, and Garmin-or-WHOOP recovery-series isolation.
- Full-block planning: `skills/generate-running-plan/`. It is an independent,
  explicitly invoked skill that collects its own additional inputs and builds a
  complete Week 1-12 plan from the training library. It does not replace
  onboarding and is not called automatically by the rolling weekly workflow.
- Pace calibration: `skills/recalibrate-running-paces/`. It owns the
  evidence-gated pace state machine used by analysis, retrospective, and
  next-week planning; provisional paces must not leak into ordinary multiweek
  prescriptions.
- Coaching core: the other skills and their training references. Provider work must not change heart-rate-zone math, readiness thresholds, load formulas, progression rules, or planning doctrine.

Keep the Claude and Codex manifest name/version aligned. Do not bundle credentials or an absolute local MCP executable. Users register only the providers they choose; onboarding verifies them before use.

An athlete workspace may enable multiple providers, but live activities come
from exactly one explicit `activity_primary` (`garmin` or `strava`). Never
silently fall back or combine provider activity records. Recovery routing is a
separate single choice (`garmin` or `whoop`). Validate updates against the last
accepted provider state; primary-change authorization flags are permitted only
after the user's corresponding explicit choice.

## Verification

Run from the repository root:

```bash
python3 -m pytest skills -q
./dev/check_no_personal_data.sh
bash dev/check_plugin_command_namespace.sh
bash dev/check_cross_host_compat.sh
bash dev/test_installer.sh
bash dev/smoke_test_claude_plugin.sh
bash dev/smoke_test_codex_plugin.sh
claude plugin validate .
```

The smoke tests use isolated temporary host configuration roots and do not
change the user's normal Claude Code or Codex configuration.
