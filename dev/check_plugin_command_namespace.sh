#!/usr/bin/env bash
# Plugin slash commands are always namespaced by Claude Code. Keep every
# user-facing onboarding instruction aligned with the installed command.
set -euo pipefail

command_name='/running-coach:coach-init'
user_docs=(README.md .claude-plugin/plugin.json)

for file in "${user_docs[@]}"; do
  if rg -n -F '/coach-init' "$file"; then
    echo "FAIL: $file advertises an unnamespaced /coach-init command."
    exit 1
  fi
  if ! rg -q -F "$command_name" "$file"; then
    echo "FAIL: $file does not advertise $command_name."
    exit 1
  fi
done

frontmatter=$(sed -n '1,4p' skills/coach-init/SKILL.md)
if printf '%s\n' "$frontmatter" | rg -F '/coach-init'; then
  echo 'FAIL: coach-init skill frontmatter advertises an unnamespaced command.'
  exit 1
fi
if ! printf '%s\n' "$frontmatter" | rg -q -F "$command_name"; then
  echo "FAIL: coach-init skill frontmatter does not advertise $command_name."
  exit 1
fi

echo "OK: user-facing docs advertise $command_name."
