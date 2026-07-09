#!/usr/bin/env bash
# Tripwire, not proof: greps engine files for unambiguous personal tokens
# from the source system. Extend the list whenever a new personal fact is
# spotted during porting.
set -u
TARGET_DIRS=(skills commands README.md)
# Token ; why it is personal
TOKENS=(
  '83\.46'            # body weight
  '6g7prgG5j2chf5f5'  # Todoist project id
  'America/Los_Angeles'
  '\b45\.3\b'         # prior VO2max peak
  '\b43\.3\b'         # VO2max start value
  '\b37\.6\b'         # VO2max origin value
  '2026-03-25'        # illness date
  'lake'              # lake-loop hydration quirk
  '湖'
  '膝盖'               # knee cap quirk
  'Todoist'           # v1 has no Todoist; extension point must not name it
  'oliverxu'
  'zhengyangxu'
)
fail=0
for tok in "${TOKENS[@]}"; do
  hits=$(grep -rniE --exclude-dir=__pycache__ --exclude='*.pyc' "$tok" "${TARGET_DIRS[@]}" 2>/dev/null)
  if [ -n "$hits" ]; then
    echo "LEAK [$tok]:"; echo "$hits"; fail=1
  fi
done
[ $fail -eq 0 ] && echo "OK: no personal tokens found in engine files."
exit $fail
