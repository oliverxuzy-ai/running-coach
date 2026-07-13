#!/usr/bin/env bash

set -eu

: "${MOCK_LOG:?MOCK_LOG must point to the installer test log}"

printf '%s' "${0##*/}" >>"$MOCK_LOG"
for arg in "$@"; do
  printf '\t%s' "$arg" >>"$MOCK_LOG"
done
printf '\n' >>"$MOCK_LOG"
