#!/usr/bin/env bash

set -eu

HOST_NAME=${0##*/}
JOINED_ARGS=$*

: "${MOCK_LOG:?MOCK_LOG must point to the installer test log}"

printf '%s' "$HOST_NAME" >>"$MOCK_LOG"
for arg in "$@"; do
  printf '\t%s' "$arg" >>"$MOCK_LOG"
done
printf '\n' >>"$MOCK_LOG"

if [ -n "${MOCK_FAIL_FEATURE:-}" ] && [ "$JOINED_ARGS" = "$MOCK_FAIL_FEATURE" ]; then
  exit 64
fi

case "$JOINED_ARGS" in
  *--help)
    exit 0
    ;;
  "mcp list")
    printf '%s\n' "${MOCK_MCP_LIST:-}"
    ;;
  "mcp get "*)
    [ "${MOCK_MCP_GET_FAIL:-0}" -eq 0 ] || exit 65
    printf '%s\n' "${MOCK_MCP_DETAIL:-}"
    ;;
esac
