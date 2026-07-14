#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
claude_bin="$(command -v claude || true)"
if [[ -z "$claude_bin" ]]; then
  echo "claude CLI is required" >&2
  exit 1
fi

tmp_root="$(mktemp -d "${TMPDIR:-/tmp}/running-coach-claude.XXXXXX")"
trap 'rm -rf "$tmp_root"' EXIT

mkdir -p \
  "$tmp_root/home" \
  "$tmp_root/config" \
  "$tmp_root/xdg-config" \
  "$tmp_root/xdg-cache" \
  "$tmp_root/xdg-state" \
  "$tmp_root/work"

# Claude Code stores plugin marketplaces, install state, and cache data under
# CLAUDE_CONFIG_DIR. HOME and the XDG roots are isolated as a second boundary,
# and commands run outside the repository so project/local settings cannot be
# mistaken for user-level discovery.
export HOME="$tmp_root/home"
export CLAUDE_CONFIG_DIR="$tmp_root/config"
export XDG_CONFIG_HOME="$tmp_root/xdg-config"
export XDG_CACHE_HOME="$tmp_root/xdg-cache"
export XDG_STATE_HOME="$tmp_root/xdg-state"
export NO_COLOR=1
export TERM=dumb

run_claude() {
  (cd "$tmp_root/work" && "$claude_bin" "$@")
}

marketplace_log="$tmp_root/marketplace.log"
if ! run_claude plugin marketplace add "$repo_root" --scope user \
  >"$marketplace_log" 2>&1; then
  cat "$marketplace_log" >&2
  exit 1
fi

available_json="$tmp_root/available.json"
run_claude plugin list --available --json >"$available_json"

install_log="$tmp_root/install.log"
if ! run_claude plugin install running-coach@running-coach-dev --scope user \
  >"$install_log" 2>&1; then
  cat "$install_log" >&2
  exit 1
fi

installed_json="$tmp_root/installed.json"
details_txt="$tmp_root/details.txt"
run_claude plugin list --json >"$installed_json"
run_claude plugin details running-coach@running-coach-dev >"$details_txt"

python3 - \
  "$repo_root" \
  "$CLAUDE_CONFIG_DIR" \
  "$available_json" \
  "$installed_json" \
  "$details_txt" <<'PY'
import collections
import json
import pathlib
import re
import sys

repo_root = pathlib.Path(sys.argv[1]).resolve()
config_root = pathlib.Path(sys.argv[2]).resolve()
available_path = pathlib.Path(sys.argv[3])
installed_path = pathlib.Path(sys.argv[4])
details_path = pathlib.Path(sys.argv[5])

manifest = json.loads((repo_root / ".claude-plugin/plugin.json").read_text())
marketplace = json.loads(
    (repo_root / ".claude-plugin/marketplace.json").read_text()
)
plugin_name = manifest["name"]
marketplace_name = marketplace["name"]
plugin_id = f"{plugin_name}@{marketplace_name}"

if plugin_id != "running-coach@running-coach-dev":
    raise SystemExit(f"Unexpected Claude plugin id: {plugin_id}")

available = json.loads(available_path.read_text())
available_ids = {
    item.get("pluginId") for item in available.get("available", [])
}
if plugin_id not in available_ids:
    raise SystemExit(
        f"Local marketplace did not advertise {plugin_id}: "
        f"{sorted(item for item in available_ids if item)}"
    )

installed = json.loads(installed_path.read_text())
matches = [item for item in installed if item.get("id") == plugin_id]
if len(matches) != 1:
    raise SystemExit(
        f"Expected one installed {plugin_id}, found {len(matches)}"
    )
installation = matches[0]
if installation.get("version") != manifest["version"]:
    raise SystemExit(
        "Installed Claude plugin version differs from its manifest: "
        f"{installation.get('version')!r} != {manifest['version']!r}"
    )
if installation.get("scope") != "user" or not installation.get("enabled"):
    raise SystemExit(f"Claude plugin is not enabled at isolated user scope: {installation}")

install_path = pathlib.Path(installation["installPath"]).resolve()
expected_path = (
    config_root
    / "plugins/cache"
    / marketplace_name
    / plugin_name
    / manifest["version"]
).resolve()
if install_path != expected_path:
    raise SystemExit(
        "Claude loaded the plugin outside the isolated cache: "
        f"{install_path} != {expected_path}"
    )

command_path = install_path / "commands/coach-init.md"
if not command_path.is_file():
    raise SystemExit(f"Installed onboarding command is missing: {command_path}")
command_text = command_path.read_text()
if "running-coach:coach-init" not in command_text:
    raise SystemExit("Installed onboarding command does not invoke the namespaced skill")

expected_skills = {
    "coach-init",
    "data-access",
    "fitness-model",
    "generate-running-plan",
    "recalibrate-running-paces",
    "training-analysis",
    "weekly-plan-gen",
    "weekly-retro",
}
cached_skills = {}
for skill_file in sorted((install_path / "skills").glob("*/SKILL.md")):
    match = re.search(r"(?m)^name:\s*([^\n]+)$", skill_file.read_text())
    if not match:
        raise SystemExit(f"Installed skill has no frontmatter name: {skill_file}")
    cached_skills[match.group(1).strip()] = skill_file
if set(cached_skills) != expected_skills:
    raise SystemExit(
        "Unexpected cached Claude skill set: "
        f"expected {sorted(expected_skills)}, got {sorted(cached_skills)}"
    )

# Claude Code 2.1.x presents legacy commands and skills together in the
# component inventory. The duplicate coach-init entry therefore proves that
# both commands/coach-init.md and skills/coach-init/SKILL.md were discovered.
details = details_path.read_text()
details = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", details)
inventory = re.search(
    r"(?ms)^Component inventory\s*$\s*"
    r"Skills \((\d+)\)\s+(.*?)^\s*Agents \(",
    details,
)
if not inventory:
    raise SystemExit(f"Claude plugin details did not expose a skill inventory:\n{details}")
discovered_count = int(inventory.group(1))
discovered = [
    item.strip()
    for item in re.sub(r"\s+", " ", inventory.group(2)).split(",")
    if item.strip()
]
expected_inventory = collections.Counter(expected_skills)
expected_inventory["coach-init"] += 1
if discovered_count != 9 or collections.Counter(discovered) != expected_inventory:
    raise SystemExit(
        "Unexpected Claude component discovery: "
        f"count={discovered_count}, components={discovered}"
    )
PY

echo "Claude plugin smoke test OK: /running-coach:coach-init and eight cached skills discovered (isolated CLAUDE_CONFIG_DIR)"
