# End-to-End Verification

Status: **PARTIAL**. The version 0.3.0 eight-skill integration passes its
updated static contracts, complete repository test suite, installer harness,
and both isolated host installs. Live-account replay and a real cold start
remain open because this repository deliberately contains no athlete account
or export data.
WHOOP-specific local installation and acceptance are deferred at the user's
request.

This log never records athlete data, OAuth secrets, tokens, provider response
bodies, or copied training history. Record only aggregate pass/fail results.

## Version 0.3.0 integration checks

Do not infer a pass from the 0.2.0 baseline. Record each updated check only
after running it against the eight-skill tree.

| Check | Result | Evidence |
| --- | --- | --- |
| JSON, shell, and diff hygiene | PASS | Both plugin manifests and the Claude marketplace parse as JSON; the updated cross-host and smoke-test scripts pass `bash -n`; `git diff --check` passes. |
| Exact eight-skill cross-host contract | PASS | `dev/check_cross_host_compat.sh` reports aligned version 0.3.0 manifests and exactly eight shared skills; it also checks both new prompt namespaces and runtime files, the initial pace-state JSON shape, the coach-init pace-state migration link, and the existing provider contracts. |
| Plugin and skill validators | PASS | The Codex plugin-creator validator accepts the 0.3.0 manifest and eight-skill tree; `claude plugin validate .` accepts the Claude marketplace and manifest; skill-creator validation accepts both new skills; their bundle audits pass 1,613 and 93 checks respectively. |
| Command namespace | PASS | `dev/check_plugin_command_namespace.sh` still accepts the documented namespaced onboarding entries. The cross-host check separately enforces the two new Codex prompt namespaces. |
| Installer isolated harness | PASS | `dev/test_installer.sh` passes 58 assertions without touching normal user configuration. |
| Claude isolated install | PASS | `dev/smoke_test_claude_plugin.sh` discovers eight cached skills plus the legacy `coach-init` command under an isolated `CLAUDE_CONFIG_DIR`. |
| Codex isolated install | PASS | `dev/smoke_test_codex_plugin.sh` loads all eight cached skills and the two new namespaced prompts under an isolated `CODEX_HOME`. |
| Full unit and privacy suite | PASS | The declared development requirements complete 175 tests; `dev/check_no_personal_data.sh` passes; no generated files remain in either new skill bundle. |

## Version 0.2.0 baseline checks

These results describe the last accepted six-skill baseline. They remain useful
regression evidence but do not validate the 0.3.0 integration.

| Check | Result | Evidence |
| --- | --- | --- |
| Claude manifest | PASS | `claude plugin validate .` passes for version 0.2.0. |
| Codex manifest | PASS | The Codex plugin validator accepts `.codex-plugin/plugin.json`; `dev/check_cross_host_compat.sh` also verifies aligned host manifests, all six shared skills, the workspace templates, Garmin allowlist parity, single-primary normalizer contracts, and pinned MCP packages. |
| Claude isolated install | PASS | `dev/smoke_test_claude_plugin.sh` uses temporary host roots, installs version 0.2.0, and verifies the namespaced command plus all six cached skills. |
| Codex isolated install | PASS | `dev/smoke_test_codex_plugin.sh` installed and listed the plugin under a temporary `CODEX_HOME`; the normal user configuration was untouched. Re-running the helper was idempotent. |
| Command/skill namespace | PASS | `dev/check_plugin_command_namespace.sh` verifies Claude `/running-coach:coach-init` and Codex `$running-coach:coach-init`, and rejects the unnamespaced Claude command. |
| Installer dry runs | PASS | Claude/Codex × Garmin/Strava/WHOOP plans render; WHOOP secrets are redacted; a missing WHOOP credential fails before plugin mutation; an existing same-name Garmin entry is preserved. |
| Installer isolated harness | PASS | `dev/test_installer.sh` runs 58 assertions with mock Claude/Codex CLIs and temporary config roots. It covers Garmin/Strava selection, exact commands and pins, Python/host feature preflight, user-scope reuse, disabled/broken/wrong-scope entries, auth failure, and dry-run isolation without reading or changing normal user configuration. |
| Existing local Garmin reuse | PASS | The installed Garmin auth verifier reports valid tokens; Claude reports the existing `garmin` MCP Connected, Codex reports it enabled, and both `--skip-plugin` installer paths reuse it without changing configuration or fetching athlete data. |
| Shared skill validation | PASS | The Codex skill validator accepts all six shared skills, including the data-access agent metadata. |
| Provider state contract | PASS | `validate_state.py` has 73 tests for typed snapshots plus previous-state transitions, enabled-provider consent, a required sole Garmin-or-Strava primary whenever activity access is usable, explicit authorization for primary changes, retained activity/recovery choices and recovery definitions through outages, candidate/previous path-alias rejection, zero-or-one discovery routing, timestamps, malformed values, and scrubbed failures. |
| Primary activity normalizer | PASS | `normalize_primary_activities.py` has 46 tests for binding the CLI to validated workspace state, rejecting outage or mismatched providers, deterministic provider-scoped UUID5 IDs, capability provenance, coherent Garmin/Strava timestamps and DST, malformed input, atomic output, hard-link/case-alias overwrite protection, scrubbed I/O failures, and rejection of legacy cross-provider fields. |
| Legacy workspace migration | PASS | `migrate_workspace.py` has 10 tests proving profiles/plans/quirks/provider state and any legacy cache are never overwritten, including concurrent file creation, while missing host twins/state are added or previewed. |
| Unit and script tests | PASS | The declared development environment completed `python -m pytest skills -v` with 145 passing tests. |
| Personal-data leakage guard | PASS | `dev/check_no_personal_data.sh` passes. |
| Diff hygiene | PASS | `git diff --check` passes. |

## Live checks still required

Run these only in an athlete-owned workspace with explicit permission. Do not
copy provider payloads or computed athlete values into this log.

### 1. Provider capability smoke test

With Garmin and Strava both registered, start a fresh Claude Code or Codex
session and run onboarding through Phase 1 only. Confirm that:

- discovery does not depend on the MCP server alias or host-added tool prefix;
- a real read-only probe distinguishes `verified` from merely `advertised`;
- the user chooses exactly one activity primary;
- the non-primary provider is not queried for activities;
- an unavailable primary retains the user's choice, clears discovery, and does
  not fall back to another healthy provider; and
- a candidate that changes either primary fails previous-state validation
  without the matching explicit authorization flag.

WHOOP capability/serialization acceptance is intentionally deferred; do not
install or authenticate it as part of the current sign-off.

### 2. Single-primary activity replay

With an athlete who has a Garmin-recorded run also visible in Strava, select
Garmin as activity primary and confirm only Garmin activity tools are called,
the state-bound normalizer accepts only Garmin records, keeps Garmin
field/capability provenance, produces the same UUID5 on repeated runs, and
creates no activity index. Repeat with Strava selected and confirm Garmin
activity tools are not called. Mark the selected primary unavailable and
confirm normalization refuses the outage state rather than accepting records.

### 3. Recovery-primary cold start

Complete one cold start with Garmin recovery. Confirm Garmin daily RHR comes from
`allMetrics.metricsMap.WELLNESS_RESTING_HEART_RATE[0].value` and nightly HRV
from the MCP's `last_night_avg_hrv_ms`; a missing nightly value is not replaced
by `weekly_avg_hrv_ms` or another device; and switching primary requires a new
baseline. Verify Week 1 volume remains observed volume with no step-up. WHOOP
recovery-primary acceptance remains a later, separate check.

### 4. Real import channel

With permission, place a real FIT, CSV, or Apple Health `export.xml` in a
temporary ignored `dev/fixtures/` directory, then run:

```bash
python3 skills/coach-init/scripts/parse_imports.py dev/fixtures/<file> \
  -o /private/tmp/baseline-history.json
python3 -m json.tool /private/tmp/baseline-history.json
```

Record only whether JSON is valid, fields are plausible, and short-history
warnings behave correctly. Remove the source and generated file afterward.

## Completion gate

Mark this document **PASS** only after all four live checks pass, then run:

```bash
python3 -m pytest skills -v
./dev/check_no_personal_data.sh
./dev/check_plugin_command_namespace.sh
./dev/check_cross_host_compat.sh
./dev/test_installer.sh
./dev/smoke_test_claude_plugin.sh
./dev/smoke_test_codex_plugin.sh
claude plugin validate .
git diff --check
```
