#!/usr/bin/env bash
# Plugin slash commands are always namespaced by Claude Code. Keep every
# user-facing onboarding instruction aligned with the installed command.
set -euo pipefail

claude_command='/running-coach:coach-init'
codex_skill='$running-coach:coach-init'
user_docs=(README.md)

for file in "${user_docs[@]}"; do
  if rg -n '/coach-init([^/[:alnum:]_-]|$)' "$file"; then
    echo "FAIL: $file advertises an unnamespaced /coach-init command."
    exit 1
  fi
  if ! rg -q -F "$claude_command" "$file"; then
    echo "FAIL: $file does not advertise $claude_command."
    exit 1
  fi
  if ! rg -q -F "$codex_skill" "$file"; then
    echo "FAIL: $file does not advertise $codex_skill."
    exit 1
  fi
done

frontmatter=$(sed -n '1,4p' skills/coach-init/SKILL.md)
if printf '%s\n' "$frontmatter" | rg '/coach-init([^/[:alnum:]_-]|$)'; then
  echo 'FAIL: coach-init skill frontmatter advertises an unnamespaced command.'
  exit 1
fi
if ! printf '%s\n' "$frontmatter" | rg -q -F "$claude_command"; then
  echo "FAIL: coach-init skill frontmatter does not advertise $claude_command."
  exit 1
fi
if ! printf '%s\n' "$frontmatter" | rg -q -F "$codex_skill"; then
  echo "FAIL: coach-init skill frontmatter does not advertise $codex_skill."
  exit 1
fi

echo "OK: user-facing docs advertise $claude_command and $codex_skill."
