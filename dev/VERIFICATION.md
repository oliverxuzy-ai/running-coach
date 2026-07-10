# End-to-End Verification

Status: **PARTIAL**. Source, install, privacy, and command-registration checks
have passed. The live Strava/WHOOP replay, real cold start, and real-file import
test remain intentionally open until a Claude Code session with available quota
can run them.

This log never records athlete data, OAuth secrets, tokens, or copied training
history. Record only aggregate pass/fail results here.

## Completed checks

| Check | Result | Evidence |
| --- | --- | --- |
| Marketplace manifest | PASS | `claude plugin validate .` completed without warnings after adding the marketplace description. |
| Local marketplace installation | PASS | `claude plugin marketplace add <repo>` and `claude plugin install running-coach@running-coach-dev` installed version 0.1.0 at user scope. |
| Installed-update path | PASS | `claude plugin update running-coach@running-coach-dev` updated the installed plugin from 0.1.0 to 0.1.1. `claude plugin details` reports the updated version and namespaced onboarding command. |
| Command namespace | PASS | A fresh non-interactive invocation rejected `/coach-init` as unknown. Claude Code's local plugin documentation requires plugin commands to use `/<plugin-name>:<command>`. User-facing docs, manifest, and skill frontmatter now consistently use `/running-coach:coach-init`; `bash dev/check_plugin_command_namespace.sh` enforces this. |
| Unit and script tests | PASS | `python -m pytest skills -q` completed with 16 passing tests. |
| Personal-data leakage guard | PASS | `./dev/check_no_personal_data.sh` completed successfully. |
| Diff hygiene | PASS | `git diff --check` completed successfully before the associated commits. |

## Verification blocked by Claude Code session quota

The local Claude Code CLI reported that its session quota resets at 20:50 PDT.
No MCP query or athlete workspace write was made after that response. Run the
following in a **fresh Claude Code session** after the quota is available.

### 1. Command and MCP smoke test

```text
/running-coach:coach-init /private/tmp/rc-install-probe
```

Stop after Phase 1. Confirm that the command and `coach-init` skill load, that
the Strava connection probe succeeds, and that one WHOOP probe succeeds. Make
WHOOP calls serially. Do not create a profile or plan in this smoke test.

Expected: no missing-file error, `/running-coach:coach-init` resolves, Strava
is reachable, and WHOOP reports either connected or the documented degraded
mode.

### 2. Golden replay

In `/private/tmp/rc-golden`, create an athlete workspace profile from the
source training workspace, not from plugin files. Then use the installed
`training-analysis` and `weekly-retro` skills against the selected historical
week's live Strava/WHOOP data.

Record a comparison table here for EF, decoupling, dwell seconds,
monotony/strain, both 80/20 calibrations, and each day's completion state.
Any material conclusion difference is a porting bug and must be fixed before
this row can pass.

### 3. Real cold start

In `/private/tmp/rc-coldstart`, run:

```text
/running-coach:coach-init /private/tmp/rc-coldstart
```

Complete the required athlete interview. Compare the resulting profile with the
source workspace only inside the temporary workspace. Record only pass/fail
tolerances here: resting HR within one beat, observed max HR, Z2 cap within one
beat, a threshold anchor near the current calibration, and Week 1 volume with
no step-up from observed volume.

### 4. Real import channel

No FIT, CSV, or Apple Health `export.xml` fixture was available in the checked
side-project directories. Obtain one real export with permission, place it in
`dev/fixtures/` temporarily, then run:

```bash
python3 skills/coach-init/scripts/parse_imports.py dev/fixtures/<file> -o /private/tmp/baseline-history.json
python3 -m json.tool /private/tmp/baseline-history.json | head -40
```

Record only whether the JSON is valid, the fields are plausible, and any
short-history warning appears. Do not commit the source export or the generated
baseline file. Remove both after recording the result.

## Completion gate

Mark this document **PASS** only after all four live checks above pass, then
run:

```bash
python -m pytest skills -v
./dev/check_no_personal_data.sh
git status --porcelain
```

The worktree must be clean apart from this verification log before its final
verification commit.
