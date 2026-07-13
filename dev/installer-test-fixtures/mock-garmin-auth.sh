#!/usr/bin/env bash

set -eu

: "${MOCK_LOG:?MOCK_LOG must point to the installer test log}"

printf 'garmin-mcp-auth' >>"$MOCK_LOG"
for arg in "$@"; do
  printf '\t%s' "$arg" >>"$MOCK_LOG"
done
printf '\n' >>"$MOCK_LOG"

if [ "${1:-}" = "--verify" ] && [ "${MOCK_GARMIN_VERIFY:-ok}" = "fail" ]; then
  exit 1
fi
