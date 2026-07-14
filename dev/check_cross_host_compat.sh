#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

python3 - <<'PY'
import json
import pathlib
import re

root = pathlib.Path.cwd()
claude = json.loads((root / ".claude-plugin/plugin.json").read_text())
codex = json.loads((root / ".codex-plugin/plugin.json").read_text())
market = json.loads((root / ".claude-plugin/marketplace.json").read_text())

for key in ("name", "version"):
    if claude.get(key) != codex.get(key):
        raise SystemExit(f"manifest mismatch for {key}: {claude.get(key)!r} != {codex.get(key)!r}")

if codex.get("skills") != "./skills/":
    raise SystemExit("Codex manifest must point skills at ./skills/")
if codex.get("mcpServers") and not (root / ".mcp.json").is_file():
    raise SystemExit("Codex manifest declares mcpServers but .mcp.json is absent")
starter_prompts = codex.get("interface", {}).get("defaultPrompt", [])
if not isinstance(starter_prompts, list) or len(starter_prompts) > 3:
    raise SystemExit("Codex interface.defaultPrompt must contain at most three prompts")
if any(not isinstance(prompt, str) or not prompt or len(prompt) > 128 for prompt in starter_prompts):
    raise SystemExit("Codex starter prompts must be non-empty strings of at most 128 characters")

entries = {item.get("name"): item for item in market.get("plugins", [])}
entry = entries.get(claude["name"])
if not entry or entry.get("source") != "./":
    raise SystemExit("legacy-compatible marketplace must expose running-coach from ./")

skills = {}
for skill_file in sorted((root / "skills").glob("*/SKILL.md")):
    text = skill_file.read_text()
    match = re.search(r"(?m)^name:\s*([^\n]+)$", text)
    if not match:
        raise SystemExit(f"missing skill name: {skill_file}")
    name = match.group(1).strip()
    if name in skills:
        raise SystemExit(f"duplicate skill name {name}: {skill_file} and {skills[name]}")
    skills[name] = skill_file

required = {
    "coach-init",
    "data-access",
    "fitness-model",
    "generate-running-plan",
    "recalibrate-running-paces",
    "training-analysis",
    "weekly-plan-gen",
    "weekly-retro",
}
if set(skills) != required:
    raise SystemExit(
        "unexpected shared skill set: "
        f"missing {sorted(required - skills.keys())}, "
        f"extra {sorted(skills.keys() - required)}"
    )

for skill_name in ("generate-running-plan", "recalibrate-running-paces"):
    agent_file = root / "skills" / skill_name / "agents/openai.yaml"
    if not agent_file.is_file():
        raise SystemExit(f"missing Codex agent metadata: {agent_file}")
    expected_prompt_name = f"$running-coach:{skill_name}"
    if expected_prompt_name not in agent_file.read_text():
        raise SystemExit(
            f"{skill_name} default prompt is not plugin-namespaced as "
            f"{expected_prompt_name}"
        )

required_skill_files = {
    "generate-running-plan": (
        "scripts/audit.py",
        "scripts/pace.py",
        "scripts/plan.py",
        "scripts/render_catalog.py",
        "references/athlete-input.schema.json",
        "references/workout-catalog.json",
    ),
    "recalibrate-running-paces": (
        "scripts/apply_state.py",
        "scripts/audit.py",
        "scripts/calibrate.py",
        "references/calibration-input.schema.json",
        "references/calibration-output.schema.json",
        "references/pace-state-template.json",
        "references/pace-state.schema.json",
    ),
}
for skill_name, relative_paths in required_skill_files.items():
    for relative_path in relative_paths:
        required_file = root / "skills" / skill_name / relative_path
        if not required_file.is_file():
            raise SystemExit(f"{skill_name} runtime contract is missing {relative_path}")

pace_state_template_path = (
    root
    / "skills/recalibrate-running-paces/references/pace-state-template.json"
)
pace_state_template = json.loads(pace_state_template_path.read_text())
if pace_state_template.get("schema_version") != "running-pace-state.v1":
    raise SystemExit("pace-state template has an unexpected schema_version")
if pace_state_template.get("revision") != 0:
    raise SystemExit("pace-state template revision must initialize at 0")
if pace_state_template.get("records") != []:
    raise SystemExit("pace-state template records must initialize as an empty array")

workspace_migration = (
    root / "skills/coach-init/scripts/migrate_workspace.py"
).read_text()
for required_text in (
    "PACE_STATE_TEMPLATE",
    "recalibrate-running-paces",
    "pace-state-template.json",
):
    if required_text not in workspace_migration:
        raise SystemExit(
            "coach-init migration does not explicitly reference "
            f"the pace-state template through {required_text}"
        )

source_template_text = (root / "skills/coach-init/templates/data-sources-template.json").read_text()
source_template = json.loads(source_template_text)
if "{" in source_template_text.replace("{\n", "", 1):
    # Catch templating tokens such as {garmin|whoop|null}; the file must be a
    # real typed JSON skeleton, not string substitution masquerading as JSON.
    if re.search(r"\{[^\"\n]+(?:\||, or |ISO_)[^\"\n]*\}", source_template_text):
        raise SystemExit("data-sources template contains string placeholders")

semantic_capabilities = {
    "identity.read",
    "activity.list",
    "activity.summary",
    "activity.laps",
    "activity.streams.hr",
    "activity.streams.pace",
    "activity.streams.power",
    "activity.location",
    "activity.weather",
    "activity.gear",
    "recovery.rhr",
    "recovery.hrv",
    "recovery.sleep",
    "fitness.vo2max",
    "fitness.lactate_threshold",
}
if set(source_template.get("providers", {})) != {"garmin", "strava", "whoop"}:
    raise SystemExit("data-sources template must initialize all selectable providers")
for provider, state in source_template["providers"].items():
    if set(state.get("capabilities", {})) != semantic_capabilities:
        raise SystemExit(f"{provider} template does not cover every semantic capability")
routing = source_template.get("routing", {})
if routing.get("enabled_providers") != []:
    raise SystemExit("enabled_providers template default must be a real empty JSON array")
if routing.get("activity_primary", "missing") is not None:
    raise SystemExit("activity_primary template default must be JSON null")
if routing.get("activity_discovery") != []:
    raise SystemExit("activity_discovery template default must be a real empty JSON array")
if "activity_authority_policy" in routing:
    raise SystemExit("obsolete multi-provider activity authority policy is still present")
for key in ("recovery_primary", "recovery_fallback"):
    if routing.get(key, "missing") is not None:
        raise SystemExit(f"{key} template default must be JSON null")
if routing.get("recovery_metric_definitions") != {"rhr": None, "hrv": None, "sleep": None}:
    raise SystemExit("recovery metric definitions must initialize as typed JSON nulls")

installer = (root / "scripts/install.sh").read_text()
garmin_ref = (root / "skills/data-access/references/garmin.md").read_text()
provider_contract = (root / "skills/data-access/references/provider-contract.md").read_text()
strava_ref = (root / "skills/data-access/references/strava.md").read_text()
whoop_ref = (root / "skills/data-access/references/whoop.md").read_text()
installer_allowlist = re.search(r'^GARMIN_ENABLED_TOOLS="([^"]+)"$', installer, re.MULTILINE)
reference_allowlist = re.search(r'## Read-only tool allowlist.*?```text\n([^\n]+)\n```', garmin_ref, re.DOTALL)
if not installer_allowlist or not reference_allowlist:
    raise SystemExit("could not locate Garmin allowlists")
if installer_allowlist.group(1).split(",") != reference_allowlist.group(1).split(","):
    raise SystemExit("Garmin installer allowlist differs from adapter contract")

for required_text in (
    "allMetrics.metricsMap.WELLNESS_RESTING_HEART_RATE[0].value",
    "last_night_avg_hrv_ms",
):
    if required_text not in garmin_ref:
        raise SystemExit(f"Garmin public field contract is missing {required_text}")
for obsolete_text in ("lastNightAvgRestingHeartRate", "hrvSummary.lastNightAvg"):
    if obsolete_text in garmin_ref:
        raise SystemExit(f"Garmin adapter uses a non-public MCP field: {obsolete_text}")
for required_text in (
    "recovery_date_local",
    "authority_reason",
    "field_provenance",
    "field_capabilities",
    "capability_provenance",
):
    if required_text not in provider_contract:
        raise SystemExit(f"canonical provider contract is missing {required_text}")
for required_text in (
    "enabled_providers",
    "not_selected",
    "activity_primary",
    "selected_activity_primary",
    "UUID5",
):
    if required_text not in provider_contract:
        raise SystemExit(f"provider contract is missing {required_text}")
data_access_skill = (root / "skills/data-access/SKILL.md").read_text()
for required_text in ("validate_state.py", "normalize_primary_activities.py"):
    if required_text not in data_access_skill:
        raise SystemExit(f"data-access workflow is missing {required_text}")
state_validator = (root / "skills/data-access/scripts/validate_state.py").read_text()
for required_text in (
    "validate_transition",
    "--previous",
    "--allow-activity-primary-change",
    "--allow-recovery-primary-change",
    "os.path.samefile",
):
    if required_text not in state_validator:
        raise SystemExit(f"state transition guard is missing {required_text}")
normalizer = (root / "skills/data-access/scripts/normalize_primary_activities.py").read_text()
for required_text in (
    "CANONICAL_ID_NAMESPACE",
    "selected_activity_primary",
    "--state",
    "os.path.samefile",
):
    if required_text not in normalizer:
        raise SystemExit(f"single-primary normalizer is missing {required_text}")
for obsolete_text in ("activity_index", "--write-index", "origin_ids", "garmin_native"):
    if obsolete_text in normalizer:
        raise SystemExit(f"single-primary normalizer still contains {obsolete_text}")
for helper in (
    root / "skills/data-access/scripts/validate_state.py",
    root / "skills/data-access/scripts/normalize_primary_activities.py",
    root / "skills/coach-init/scripts/migrate_workspace.py",
):
    if not helper.is_file():
        raise SystemExit(f"provider runtime helper is missing: {helper}")
if (root / "skills/data-access/scripts/canonicalize_garmin_strava.py").exists():
    raise SystemExit("obsolete cross-provider canonicalizer still exists")
for path, text in (
    ("data-access/SKILL.md", data_access_skill),
    ("provider-contract.md", provider_contract),
    ("garmin.md", garmin_ref),
    ("strava.md", strava_ref),
):
    for obsolete_text in ("canonicalize_garmin_strava", "activity-index.json"):
        if obsolete_text in text:
            raise SystemExit(f"{path} still contains obsolete {obsolete_text}")
for required_text, adapter_text in (
    ("start_time_gmt", garmin_ref),
    ("elapsed_duration_seconds", garmin_ref),
    ("normalize_garmin_timestamps", garmin_ref),
    ("start_date_local", strava_ref),
    ("normalize_strava_timestamps", strava_ref),
    ("Recovery.sleep_id -> Sleep.id", whoop_ref),
    ("Recovery.score.resting_heart_rate", whoop_ref),
    ("total_light_sleep_time_milli", whoop_ref),
):
    if required_text not in adapter_text:
        raise SystemExit(f"adapter canonicalization rule is missing {required_text}")

for package in ("@r-huijts/strava-mcp-server@1.2.1", "whoop-ai-mcp@0.6.0"):
    if package not in installer:
        raise SystemExit(f"installer must pin the tested MCP package: {package}")

coach_init = (root / "skills/coach-init/SKILL.md").read_text()
for required_text in ("CLAUDE.md", "AGENTS.md", "data-sources.json", "data-access"):
    if required_text not in coach_init:
        raise SystemExit(f"coach-init is missing cross-host/provider contract: {required_text}")

if (root / "skills/coach-init/templates/workspace-claude-md.md").exists():
    raise SystemExit("obsolete Claude-only workspace template still exists")
if not (root / "skills/coach-init/templates/workspace-agent-md.md").is_file():
    raise SystemExit("shared workspace instruction template is missing")

print(f"Cross-host contract OK: {claude['name']} {claude['version']}, {len(skills)} shared skills")
PY

python3 skills/data-access/scripts/validate_state.py \
  skills/coach-init/templates/data-sources-template.json >/dev/null

if git check-ignore -q .codex-plugin/plugin.json; then
  echo ".codex-plugin/plugin.json is unexpectedly ignored" >&2
  exit 1
fi
