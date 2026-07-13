#!/usr/bin/env bash

# Black-box installer checks using only temporary mock host CLIs. The real
# Claude/Codex configuration and the user's provider accounts are never read or
# changed. Keep this script compatible with macOS Bash 3.2.

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
REPO_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd -P)
INSTALLER="$REPO_ROOT/scripts/install.sh"
FIXTURE_DIR="$SCRIPT_DIR/installer-test-fixtures"
TMP_ROOT=$(mktemp -d "${TMPDIR:-/tmp}/running-coach-installer.XXXXXX")
MOCK_BIN="$TMP_ROOT/bin"
TEST_COUNT=0

EXPECTED_GARMIN_TOOLS="get_user_profile,get_activities_by_date,get_activity,get_activity_splits,get_activity_typed_splits,get_activity_split_summaries,get_activity_fit_data,get_activity_hr_in_timezones,get_activity_power_in_timezones,get_activity_gear,get_gear,get_activity_weather,get_activity_exercise_sets,get_hrv_data,get_rhr_day,get_heart_rates_summary,get_sleep_summary,get_sleep_data,get_morning_training_readiness,get_training_readiness,get_training_status,get_vo2max_trend,get_lactate_threshold,get_personal_record,get_race_predictions,get_training_load_trend"
EXPECTED_STRAVA_PACKAGE="@r-huijts/strava-mcp-server@1.2.1"
EXPECTED_GARMIN_COMMIT="4b158d414aa440350c0b5fb2e6ba769bd9126771"

cleanup() {
  rm -rf "$TMP_ROOT"
}

trap cleanup EXIT HUP INT TERM

mkdir -p "$MOCK_BIN"
ln -s "$FIXTURE_DIR/mock-host.sh" "$MOCK_BIN/claude"
ln -s "$FIXTURE_DIR/mock-host.sh" "$MOCK_BIN/codex"
ln -s "$FIXTURE_DIR/mock-garmin-auth.sh" "$MOCK_BIN/garmin-mcp-auth"
ln -s "$FIXTURE_DIR/mock-noop.sh" "$MOCK_BIN/garmin-mcp"
ln -s "$FIXTURE_DIR/mock-noop.sh" "$MOCK_BIN/npx"
ln -s "$FIXTURE_DIR/mock-python3.sh" "$MOCK_BIN/python3"

PATH="$MOCK_BIN:/usr/bin:/bin"
export PATH

fail() {
  printf 'FAIL: %s\n' "$*" >&2
  exit 1
}

record_pass() {
  TEST_COUNT=$((TEST_COUNT + 1))
}

assert_success() {
  [ "$CASE_STATUS" -eq 0 ] || {
    sed -n '1,160p' "$CASE_OUTPUT" >&2
    fail "$CASE_NAME should succeed (exit $CASE_STATUS)"
  }
  record_pass
}

assert_failure() {
  [ "$CASE_STATUS" -ne 0 ] || fail "$CASE_NAME should fail"
  record_pass
}

assert_contains() {
  file=$1
  needle=$2
  grep -Fq -- "$needle" "$file" || fail "$CASE_NAME: expected '$needle' in $file"
  record_pass
}

assert_not_contains() {
  file=$1
  needle=$2
  if grep -Fq -- "$needle" "$file"; then
    fail "$CASE_NAME: unexpected '$needle' in $file"
  fi
  record_pass
}

assert_line() {
  file=$1
  expected=$2
  grep -Fqx -- "$expected" "$file" || fail "$CASE_NAME: missing exact command '$expected'"
  record_pass
}

prepare_case() {
  CASE_NAME=$1
  CASE_DIR="$TMP_ROOT/$CASE_NAME"
  CASE_OUTPUT="$CASE_DIR/output"
  MOCK_LOG="$CASE_DIR/commands.log"
  HOME="$CASE_DIR/home"
  CLAUDE_CONFIG_DIR="$CASE_DIR/claude-config"
  CODEX_HOME="$CASE_DIR/codex-home"

  mkdir -p "$HOME" "$CLAUDE_CONFIG_DIR" "$CODEX_HOME"
  : >"$CASE_OUTPUT"
  : >"$MOCK_LOG"

  unset MOCK_FAIL_FEATURE MOCK_GARMIN_VERIFY MOCK_MCP_DETAIL MOCK_MCP_GET_FAIL MOCK_MCP_LIST MOCK_PYTHON_TOO_OLD
  export CASE_NAME CASE_DIR CASE_OUTPUT MOCK_LOG HOME CLAUDE_CONFIG_DIR CODEX_HOME
}

run_installer() {
  set +e
  "$INSTALLER" "$@" >"$CASE_OUTPUT" 2>&1
  CASE_STATUS=$?
  set -e
}

plugin_mutation_for() {
  host=$1
  printf '%s\tplugin\tmarketplace\tadd\t%s' "$host" "$REPO_ROOT"
}

prepare_case claude_garmin_new
export MOCK_MCP_LIST="" MOCK_GARMIN_VERIFY=ok
run_installer --host claude --providers garmin
assert_success
assert_line "$MOCK_LOG" "claude"$'\t'"plugin"$'\t'"marketplace"$'\t'"add"$'\t'"--help"
assert_line "$MOCK_LOG" "claude"$'\t'"mcp"$'\t'"add"$'\t'"--help"
assert_line "$MOCK_LOG" "garmin-mcp-auth"$'\t'"--verify"
assert_line "$MOCK_LOG" "$(plugin_mutation_for claude)"
EXPECTED_COMMAND=$(printf 'claude\tmcp\tadd\t--scope\tuser\tgarmin\t-e\tGARMIN_ENABLED_TOOLS=%s\t--\t%s' "$EXPECTED_GARMIN_TOOLS" "$MOCK_BIN/garmin-mcp")
assert_line "$MOCK_LOG" "$EXPECTED_COMMAND"
assert_not_contains "$MOCK_LOG" "$EXPECTED_STRAVA_PACKAGE"

prepare_case codex_strava_new
export MOCK_MCP_LIST=""
run_installer --host codex --providers strava
assert_success
assert_line "$MOCK_LOG" "codex"$'\t'"plugin"$'\t'"add"$'\t'"--help"
assert_line "$MOCK_LOG" "$(plugin_mutation_for codex)"
assert_line "$MOCK_LOG" "codex"$'\t'"plugin"$'\t'"add"$'\t'"running-coach@running-coach-dev"
EXPECTED_COMMAND=$(printf 'codex\tmcp\tadd\tstrava\t--\tnpx\t-y\t%s' "$EXPECTED_STRAVA_PACKAGE")
assert_line "$MOCK_LOG" "$EXPECTED_COMMAND"
assert_not_contains "$MOCK_LOG" "GARMIN_ENABLED_TOOLS="

prepare_case codex_no_provider
run_installer --host codex --providers ""
assert_success
assert_line "$MOCK_LOG" "$(plugin_mutation_for codex)"
assert_not_contains "$MOCK_LOG" $'\tmcp\tadd\t'
assert_not_contains "$MOCK_LOG" "mcp"$'\t'"list"

prepare_case claude_skip_plugin
export MOCK_MCP_LIST=""
run_installer --host claude --providers strava --skip-plugin
assert_success
assert_not_contains "$MOCK_LOG" $'\tplugin\t'
EXPECTED_COMMAND=$(printf 'claude\tmcp\tadd\t--scope\tuser\tstrava\t--\tnpx\t-y\t%s' "$EXPECTED_STRAVA_PACKAGE")
assert_line "$MOCK_LOG" "$EXPECTED_COMMAND"

prepare_case claude_existing_garmin
export MOCK_MCP_LIST="garmin: configured"
export MOCK_MCP_DETAIL="garmin:
  Scope: User config (available in all your projects)
  Status: Connected
  Type: stdio"
run_installer --host claude --providers garmin
assert_success
assert_contains "$CASE_OUTPUT" "exists at user scope and reports Connected; it will be reused without changes"
assert_not_contains "$MOCK_LOG" "garmin-mcp-auth"
assert_not_contains "$MOCK_LOG" "GARMIN_ENABLED_TOOLS="

prepare_case codex_existing_strava
export MOCK_MCP_LIST="strava configured"
export MOCK_MCP_DETAIL="strava
  enabled: true
  transport: stdio"
run_installer --host codex --providers strava
assert_success
assert_contains "$CASE_OUTPUT" "exists and is enabled; it will be reused without changes"
assert_not_contains "$MOCK_LOG" "$EXPECTED_STRAVA_PACKAGE"

prepare_case claude_broken_existing
export MOCK_MCP_LIST="garmin: configured"
export MOCK_MCP_DETAIL="garmin:
  Scope: User config (available in all your projects)
  Status: Not Connected
  Type: stdio"
run_installer --host claude --providers garmin
assert_failure
assert_contains "$CASE_OUTPUT" "exists but is not connected"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for claude)"
assert_not_contains "$MOCK_LOG" "GARMIN_ENABLED_TOOLS="

prepare_case claude_project_scope_existing
export MOCK_MCP_LIST="garmin: configured"
export MOCK_MCP_DETAIL="garmin:
  Scope: Project config (shared via .mcp.json)
  Status: Connected
  Type: stdio"
run_installer --host claude --providers garmin
assert_failure
assert_contains "$CASE_OUTPUT" "exists only at a non-user Claude scope"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for claude)"
assert_not_contains "$MOCK_LOG" "GARMIN_ENABLED_TOOLS="

prepare_case codex_disabled_existing
export MOCK_MCP_LIST="strava configured"
export MOCK_MCP_DETAIL="strava
  enabled: false
  transport: stdio"
run_installer --host codex --providers strava
assert_failure
assert_contains "$CASE_OUTPUT" "exists but is disabled"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for codex)"
assert_not_contains "$MOCK_LOG" "$EXPECTED_STRAVA_PACKAGE"

prepare_case codex_plugin_feature_missing
export MOCK_FAIL_FEATURE="plugin add --help"
run_installer --host codex --providers ""
assert_failure
assert_contains "$CASE_OUTPUT" "does not expose the required plugin add command"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for codex)"

prepare_case claude_mcp_feature_missing
export MOCK_FAIL_FEATURE="mcp add --help"
run_installer --host claude --providers strava --skip-plugin
assert_failure
assert_contains "$CASE_OUTPUT" "does not expose the required MCP add command"
assert_not_contains "$MOCK_LOG" "$EXPECTED_STRAVA_PACKAGE"

prepare_case python_too_old
export MOCK_PYTHON_TOO_OLD=1
run_installer --host codex --providers ""
assert_failure
assert_contains "$CASE_OUTPUT" "requires Python 3.11 or newer"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for codex)"

prepare_case garmin_auth_invalid
export MOCK_MCP_LIST="" MOCK_GARMIN_VERIFY=fail
run_installer --host codex --providers garmin
assert_failure
assert_contains "$CASE_OUTPUT" "Garmin authentication is invalid"
assert_not_contains "$MOCK_LOG" "$(plugin_mutation_for codex)"
assert_not_contains "$MOCK_LOG" "GARMIN_ENABLED_TOOLS="

prepare_case dry_run_isolated
run_installer --host codex --providers garmin,strava --dry-run
assert_success
[ ! -s "$MOCK_LOG" ] || fail "$CASE_NAME: dry-run unexpectedly invoked a host/provider command"
record_pass
EXPECTED_DRY_GARMIN=$(printf '%q' "GARMIN_ENABLED_TOOLS=$EXPECTED_GARMIN_TOOLS")
assert_contains "$CASE_OUTPUT" "$EXPECTED_DRY_GARMIN"
assert_contains "$CASE_OUTPUT" "$EXPECTED_STRAVA_PACKAGE"

assert_contains "$REPO_ROOT/README.md" "$EXPECTED_GARMIN_COMMIT"
assert_contains "$INSTALLER" "STRAVA_MCP_PACKAGE=\"$EXPECTED_STRAVA_PACKAGE\""

printf 'Installer harness passed (%s assertions); real user configuration was not touched.\n' "$TEST_COUNT"
