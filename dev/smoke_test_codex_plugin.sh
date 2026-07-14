#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
command -v codex >/dev/null 2>&1 || {
  echo "codex CLI is required" >&2
  exit 1
}

tmp_home="$(mktemp -d "${TMPDIR:-/tmp}/running-coach-codex.XXXXXX")"
trap 'rm -rf "$tmp_home"' EXIT

export CODEX_HOME="$tmp_home"
codex plugin marketplace add "$repo_root" --json >/dev/null
codex plugin add running-coach@running-coach-dev --json >/dev/null

if ! codex plugin list | grep -Fq "running-coach"; then
  echo "Codex installed the marketplace but did not list running-coach" >&2
  exit 1
fi

python3 - "$repo_root" <<'PY'
import json
import os
import pathlib
import selectors
import subprocess
import sys
import time

repo_root = pathlib.Path(sys.argv[1]).resolve()
manifest = json.loads((repo_root / ".codex-plugin/plugin.json").read_text())
expected_names = {
    "running-coach:coach-init",
    "running-coach:data-access",
    "running-coach:fitness-model",
    "running-coach:generate-running-plan",
    "running-coach:recalibrate-running-paces",
    "running-coach:training-analysis",
    "running-coach:weekly-plan-gen",
    "running-coach:weekly-retro",
}
expected_root = (
    pathlib.Path(os.environ["CODEX_HOME"])
    / "plugins/cache/running-coach-dev/running-coach"
    / manifest["version"]
    / "skills"
).resolve()

process = subprocess.Popen(
    ["codex", "app-server", "--stdio"],
    cwd=repo_root,
    env=os.environ.copy(),
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL,
    text=True,
    bufsize=1,
)

requests = (
    {
        "method": "initialize",
        "id": 0,
        "params": {
            "clientInfo": {
                "name": "running_coach_smoke",
                "title": "Running Coach Smoke Test",
                "version": "0.1.0",
            }
        },
    },
    {"method": "initialized", "params": {}},
    {
        "method": "skills/list",
        "id": 25,
        "params": {"cwds": [str(repo_root)], "forceReload": True},
    },
)

try:
    assert process.stdin is not None
    assert process.stdout is not None
    for request in requests:
        process.stdin.write(json.dumps(request) + "\n")
    process.stdin.flush()

    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    deadline = time.monotonic() + 30
    response = None
    while time.monotonic() < deadline and response is None:
        remaining = max(0, deadline - time.monotonic())
        if not selector.select(timeout=remaining):
            break
        line = process.stdout.readline()
        if not line:
            break
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if message.get("id") == 25:
            response = message

    if response is None:
        raise SystemExit("Codex app-server did not return skills/list within 30 seconds")

    data = response.get("result", {}).get("data", [])
    if not data:
        raise SystemExit(f"Codex skills/list returned no data: {response}")
    if data[0].get("errors"):
        raise SystemExit(f"Codex skills/list errors: {data[0]['errors']}")

    plugin_skills = {
        item["name"]: item
        for item in data[0].get("skills", [])
        if item.get("name", "").startswith("running-coach:")
    }
    if set(plugin_skills) != expected_names:
        raise SystemExit(
            "Unexpected installed skill set: "
            f"expected {sorted(expected_names)}, got {sorted(plugin_skills)}"
        )

    for skill_name in (
        "data-access",
        "generate-running-plan",
        "recalibrate-running-paces",
    ):
        installed_name = f"running-coach:{skill_name}"
        default_prompt = (
            plugin_skills[installed_name]
            .get("interface", {})
            .get("defaultPrompt", "")
        )
        expected_prompt_name = f"$running-coach:{skill_name}"
        if expected_prompt_name not in default_prompt:
            raise SystemExit(
                f"Installed {skill_name} default prompt is not plugin-namespaced: "
                f"{default_prompt!r}"
            )

    for name, item in plugin_skills.items():
        skill_path = pathlib.Path(item["path"]).resolve()
        if expected_root != skill_path and expected_root not in skill_path.parents:
            raise SystemExit(f"{name} loaded outside plugin cache: {skill_path}")
finally:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
PY

echo "Codex plugin smoke test OK: eight cached skills loaded (isolated CODEX_HOME)"
