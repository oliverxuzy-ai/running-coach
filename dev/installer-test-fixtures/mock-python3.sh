#!/usr/bin/env bash
set -eu

: "${MOCK_LOG:?MOCK_LOG must point to the installer test log}"

printf 'python3' >>"$MOCK_LOG"
for arg in "$@"; do
  printf '\t%s' "$arg" >>"$MOCK_LOG"
done
printf '\n' >>"$MOCK_LOG"

if [ "${MOCK_PYTHON_TOO_OLD:-0}" -eq 1 ]; then
  exit 1
fi
exit 0
