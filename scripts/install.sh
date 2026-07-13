#!/usr/bin/env bash

# Install Running Coach for Claude Code or Codex and register selected MCP
# providers. This script intentionally stays compatible with macOS Bash 3.2.

set -eu

PROGRAM_NAME=${0##*/}
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
REPO_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd -P)

HOST=""
PROVIDERS=""
PROVIDERS_SET=0
DRY_RUN=0
SKIP_PLUGIN=0

# Keep Garmin access read-only and limited to data used by the running coach.
GARMIN_ENABLED_TOOLS="get_user_profile,get_activities_by_date,get_activity,get_activity_splits,get_activity_typed_splits,get_activity_split_summaries,get_activity_fit_data,get_activity_hr_in_timezones,get_activity_power_in_timezones,get_activity_gear,get_gear,get_activity_weather,get_activity_exercise_sets,get_hrv_data,get_rhr_day,get_heart_rates_summary,get_sleep_summary,get_sleep_data,get_morning_training_readiness,get_training_readiness,get_training_status,get_vo2max_trend,get_lactate_threshold,get_personal_record,get_race_predictions,get_training_load_trend"
STRAVA_MCP_PACKAGE="@r-huijts/strava-mcp-server@1.2.1"
WHOOP_MCP_PACKAGE="whoop-ai-mcp@0.6.0"
GARMIN_MCP_BIN=garmin-mcp
GARMIN_AUTH_BIN=garmin-mcp-auth

usage() {
  cat <<EOF
Usage: $PROGRAM_NAME --host claude|codex [options]

Install Running Coach for either Claude Code or Codex and register only the
data providers you choose.

Options:
  --host claude|codex                 Target host (required non-interactively)
  --providers garmin,strava,whoop     Comma-separated providers; may be empty
  --dry-run                           Print the plan without executing or authenticating
  --skip-plugin                       Register providers without installing the plugin
  --help                              Show this help

Examples:
  $PROGRAM_NAME --host codex --providers garmin,strava
  $PROGRAM_NAME --host claude --providers whoop
  $PROGRAM_NAME --host codex --providers "" --dry-run

WHOOP_CLIENT_ID and WHOOP_CLIENT_SECRET must already be set to register Whoop.
Secrets are never printed by this script.
EOF
}

die() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

info() {
  printf '%s\n' "$*"
}

command_display() {
  local arg display

  printf '  '
  for arg in "$@"; do
    case "$arg" in
      WHOOP_CLIENT_ID=*) display='WHOOP_CLIENT_ID=REDACTED' ;;
      WHOOP_CLIENT_SECRET=*) display='WHOOP_CLIENT_SECRET=REDACTED' ;;
      *) display=$arg ;;
    esac
    printf '%q ' "$display"
  done
  printf '\n'
}

run_command() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run]\n'
    command_display "$@"
    return 0
  fi

  command_display "$@"
  "$@"
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || die "Required command not found in PATH: $1"
}

preflight_python_runtime() {
  if [ "$DRY_RUN" -eq 1 ]; then
    info "[dry-run] Python runtime is not queried."
    return 0
  fi

  require_command python3
  python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' || \
    die "Running Coach requires Python 3.11 or newer for provider-state and canonicalization helpers."
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --host)
      [ "$#" -ge 2 ] || die "--host requires claude or codex"
      HOST=$2
      shift 2
      ;;
    --host=*)
      HOST=${1#*=}
      shift
      ;;
    --providers)
      [ "$#" -ge 2 ] || die "--providers requires a comma-separated list (or an empty string)"
      PROVIDERS=$2
      PROVIDERS_SET=1
      shift 2
      ;;
    --providers=*)
      PROVIDERS=${1#*=}
      PROVIDERS_SET=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --skip-plugin)
      SKIP_PLUGIN=1
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    --)
      shift
      [ "$#" -eq 0 ] || die "Unexpected positional argument: $1"
      ;;
    -*)
      die "Unknown option: $1"
      ;;
    *)
      die "Unexpected positional argument: $1"
      ;;
  esac
done

if [ -z "$HOST" ] && [ -t 0 ]; then
  printf 'Choose host: [1] Claude Code  [2] Codex: '
  IFS= read -r HOST_ANSWER
  case "$HOST_ANSWER" in
    1|claude|Claude) HOST=claude ;;
    2|codex|Codex) HOST=codex ;;
    *) die "Please choose 1/claude or 2/codex" ;;
  esac
fi

case "$HOST" in
  claude|codex) ;;
  "") die "Missing --host. Use --host claude or --host codex." ;;
  *) die "Unsupported host '$HOST'. Use claude or codex." ;;
esac

if [ "$PROVIDERS_SET" -eq 0 ] && [ -t 0 ]; then
  printf 'Providers (garmin,strava,whoop; comma-separated; empty for none): '
  IFS= read -r PROVIDERS
  PROVIDERS_SET=1
fi

case "$PROVIDERS" in
  ,*|*,|*,,*) die "Invalid --providers list: empty items are not allowed" ;;
esac

WANT_GARMIN=0
WANT_STRAVA=0
WANT_WHOOP=0
REUSE_GARMIN=0
REUSE_STRAVA=0

if [ -n "$PROVIDERS" ]; then
  PROVIDER_ITEMS=()
  OLD_IFS=$IFS
  IFS=,
  read -r -a PROVIDER_ITEMS <<< "$PROVIDERS"
  IFS=$OLD_IFS
  for provider in "${PROVIDER_ITEMS[@]}"; do
    provider=$(printf '%s' "$provider" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')
    case "$provider" in
      garmin) WANT_GARMIN=1 ;;
      strava) WANT_STRAVA=1 ;;
      whoop) WANT_WHOOP=1 ;;
      *)
        die "Unsupported provider '$provider'. Use garmin, strava, and/or whoop."
        ;;
    esac
  done
fi

if [ "$DRY_RUN" -eq 0 ]; then
  require_command "$HOST"
fi

info "Running Coach setup"
info "  Host: $HOST"
if [ -n "$PROVIDERS" ]; then
  info "  Providers: $PROVIDERS"
else
  info "  Providers: none"
fi
info "  Repository: $REPO_ROOT"

MCP_LIST_OUTPUT=""

check_host_feature() {
  local feature_name
  feature_name=$1
  shift

  if ! "$@" >/dev/null 2>&1; then
    die "$HOST does not expose the required $feature_name command; update $HOST before setup."
  fi
}

preflight_host_features() {
  if [ "$DRY_RUN" -eq 1 ]; then
    info "[dry-run] Host plugin/MCP features are not queried."
    return 0
  fi

  if [ "$SKIP_PLUGIN" -eq 0 ]; then
    check_host_feature "plugin" "$HOST" plugin --help
    check_host_feature "plugin marketplace add" "$HOST" plugin marketplace add --help
    if [ "$HOST" = claude ]; then
      check_host_feature "plugin install" "$HOST" plugin install --help
    else
      check_host_feature "plugin add" "$HOST" plugin add --help
    fi
  fi

  if [ "$WANT_GARMIN" -eq 1 ] || [ "$WANT_STRAVA" -eq 1 ] || [ "$WANT_WHOOP" -eq 1 ]; then
    check_host_feature "MCP management" "$HOST" mcp --help
    check_host_feature "MCP get" "$HOST" mcp get --help
    check_host_feature "MCP add" "$HOST" mcp add --help
  fi
}

load_mcp_list() {
  if [ "$DRY_RUN" -eq 1 ]; then
    info "[dry-run] MCP list is not queried; registration commands are shown as a plan."
    return 0
  fi

  info "Checking existing $HOST MCP servers..."
  if ! MCP_LIST_OUTPUT=$("$HOST" mcp list 2>&1); then
    die "Could not list $HOST MCP servers; refusing to overwrite an unknown configuration."
  fi
}

mcp_server_exists() {
  local server_name
  server_name=$1
  printf '%s\n' "$MCP_LIST_OUTPUT" | awk -v wanted="$server_name" '
    {
      first = $1
      sub(/:$/, "", first)
      if (first == wanted) found = 1
    }
    END { exit(found ? 0 : 1) }
  '
}

validate_existing_mcp() {
  local detail enabled scope scope_normalized server_name status status_normalized
  server_name=$1

  detail=$("$HOST" mcp get "$server_name" 2>&1) || \
    die "MCP server '$server_name' is listed but its configuration could not be read; refusing to reuse it."

  if [ "$HOST" = claude ]; then
    scope=$(printf '%s\n' "$detail" | awk '
      /^[[:space:]]*Scope:/ {
        line = $0
        sub(/^[[:space:]]*Scope:[[:space:]]*/, "", line)
        print line
        exit
      }
    ')
    scope_normalized=$(printf '%s' "$scope" | tr '[:upper:]' '[:lower:]')
    case "$scope_normalized" in
      *"user config"*) ;;
      "")
        die "MCP server '$server_name' exists but Claude did not report its scope; refusing to reuse it."
        ;;
      *)
        die "MCP server '$server_name' exists only at a non-user Claude scope (scope: $scope); register it at user scope before setup."
        ;;
    esac
    status=$(printf '%s\n' "$detail" | awk '
      /^[[:space:]]*Status:/ {
        line = $0
        sub(/^[[:space:]]*Status:[[:space:]]*/, "", line)
        print line
        exit
      }
    ')
    status_normalized=$(printf '%s' "$status" | tr '[:upper:]' '[:lower:]')
    case "$status_normalized" in
      *"not connected"*|*disconnected*|*failed*|*error*|*pending*|*authentication*)
        die "MCP server '$server_name' exists but is not connected (status: $status); repair or remove it before setup."
        ;;
      "")
        die "MCP server '$server_name' exists but Claude did not report its connection status; refusing to claim it is reusable."
        ;;
      *connected*)
        info "MCP server '$server_name' exists at user scope and reports Connected; it will be reused without changes."
        ;;
      *)
        die "MCP server '$server_name' exists but is not connected (status: $status); repair or remove it before setup."
        ;;
    esac
  else
    enabled=$(printf '%s\n' "$detail" | awk '
      /^[[:space:]]*enabled:/ {
        print $2
        exit
      }
    ')
    case "$enabled" in
      true)
        info "MCP server '$server_name' exists and is enabled; it will be reused without changes."
        ;;
      false)
        die "MCP server '$server_name' exists but is disabled; enable, repair, or remove it before setup."
        ;;
      *)
        die "MCP server '$server_name' exists but Codex did not report its enabled state; refusing to claim it is reusable."
        ;;
    esac
  fi
}

preflight_selected_providers() {
  if [ "$DRY_RUN" -eq 1 ]; then
    info "[dry-run] Provider dependencies and authentication are not checked."
    return 0
  fi

  if [ "$WANT_GARMIN" -eq 1 ]; then
    if mcp_server_exists garmin; then
      validate_existing_mcp garmin
      REUSE_GARMIN=1
    else
      require_command garmin-mcp
      require_command garmin-mcp-auth
      GARMIN_MCP_BIN=$(command -v garmin-mcp)
      GARMIN_AUTH_BIN=$(command -v garmin-mcp-auth)

      info "Verifying Garmin authentication..."
      if ! "$GARMIN_AUTH_BIN" --verify; then
        if [ ! -t 0 ]; then
          die "Garmin authentication is invalid. Run garmin-mcp-auth in an interactive terminal, then retry."
        fi

        info "Garmin authentication is required; starting the interactive login."
        run_command "$GARMIN_AUTH_BIN"
        "$GARMIN_AUTH_BIN" --verify || die "Garmin authentication still could not be verified."
      fi
    fi
  fi

  if [ "$WANT_STRAVA" -eq 1 ]; then
    if mcp_server_exists strava; then
      validate_existing_mcp strava
      REUSE_STRAVA=1
    else
      require_command npx
    fi
  fi

  if [ "$WANT_WHOOP" -eq 1 ] && ! mcp_server_exists whoop; then
    [ -n "${WHOOP_CLIENT_ID:-}" ] && [ -n "${WHOOP_CLIENT_SECRET:-}" ] || \
      die "Whoop was selected but WHOOP_CLIENT_ID or WHOOP_CLIENT_SECRET is missing."
    require_command npx
  fi
}

install_plugin() {
  if [ "$SKIP_PLUGIN" -eq 1 ]; then
    info "Skipping plugin installation (--skip-plugin)."
    return 0
  fi

  info "Installing plugin (safe to rerun)..."
  if [ "$HOST" = claude ]; then
    run_command claude plugin marketplace add "$REPO_ROOT"
    run_command claude plugin install running-coach@running-coach-dev
  else
    run_command codex plugin marketplace add "$REPO_ROOT"
    run_command codex plugin add running-coach@running-coach-dev
  fi
}

add_garmin() {
  if [ "$REUSE_GARMIN" -eq 1 ]; then
    return 0
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    info "[dry-run] Garmin authentication is not checked or started."
  fi

  info "Registering read-only Garmin MCP access..."
  if [ "$HOST" = claude ]; then
    run_command claude mcp add --scope user garmin \
      -e "GARMIN_ENABLED_TOOLS=$GARMIN_ENABLED_TOOLS" \
      -- "$GARMIN_MCP_BIN"
  else
    run_command codex mcp add \
      --env "GARMIN_ENABLED_TOOLS=$GARMIN_ENABLED_TOOLS" \
      garmin -- "$GARMIN_MCP_BIN"
  fi
}

add_strava() {
  if [ "$REUSE_STRAVA" -eq 1 ]; then
    return 0
  fi

  info "Registering Strava MCP..."
  if [ "$HOST" = claude ]; then
    run_command claude mcp add --scope user strava -- \
      npx -y "$STRAVA_MCP_PACKAGE"
  else
    run_command codex mcp add strava -- \
      npx -y "$STRAVA_MCP_PACKAGE"
  fi
}

add_whoop() {
  if [ "$DRY_RUN" -eq 0 ] && mcp_server_exists whoop; then
    info "MCP server 'whoop' already exists; reusing it without changes (onboarding will health-probe it)."
    return 0
  fi

  WHOOP_ID_VALUE=${WHOOP_CLIENT_ID:-WHOOP_CLIENT_ID}
  WHOOP_SECRET_VALUE=${WHOOP_CLIENT_SECRET:-WHOOP_CLIENT_SECRET}
  if [ "$DRY_RUN" -eq 1 ]; then
    WHOOP_ID_VALUE=WHOOP_CLIENT_ID
    WHOOP_SECRET_VALUE=WHOOP_CLIENT_SECRET
  fi

  info "Registering Whoop MCP (secret redacted)..."
  if [ "$HOST" = claude ]; then
    run_command claude mcp add --scope user whoop \
      -e "WHOOP_CLIENT_ID=$WHOOP_ID_VALUE" \
      -e "WHOOP_CLIENT_SECRET=$WHOOP_SECRET_VALUE" \
      -- npx -y "$WHOOP_MCP_PACKAGE"
  else
    run_command codex mcp add \
      --env "WHOOP_CLIENT_ID=$WHOOP_ID_VALUE" \
      --env "WHOOP_CLIENT_SECRET=$WHOOP_SECRET_VALUE" \
      whoop -- npx -y "$WHOOP_MCP_PACKAGE"
  fi
}

preflight_python_runtime
preflight_host_features

if [ "$WANT_GARMIN" -eq 1 ] || [ "$WANT_STRAVA" -eq 1 ] || [ "$WANT_WHOOP" -eq 1 ]; then
  load_mcp_list
  preflight_selected_providers
fi

install_plugin

if [ "$WANT_GARMIN" -eq 1 ]; then
  add_garmin
fi
if [ "$WANT_STRAVA" -eq 1 ]; then
  add_strava
fi
if [ "$WANT_WHOOP" -eq 1 ]; then
  add_whoop
fi

info "Setup complete. Restart $HOST before using Running Coach."
