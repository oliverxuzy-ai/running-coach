import json
import subprocess
import sys
import uuid
from pathlib import Path

import pytest


SKILL_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = SKILL_ROOT.parents[1]
PLAN = SKILL_ROOT / "scripts" / "plan.py"
AUDIT = SKILL_ROOT / "scripts" / "audit.py"


def confirmed_profile() -> dict:
    pace_keys = ("pace_3k", "pace_5k", "pace_10k", "pace_lt", "pace_hm")
    return {
        "planning_preferences": {
            "full_12_week_plan_requested": True,
            "primary_goal": "general aerobic development",
            "plan_start_date": "2030" + "-01-07",
            "schedule_mode": "role_based",
            "load_constraints_confirmed": True,
            "recent_quality_history_confirmed": True,
        },
        "stable_weekly_distance": 40,
        "unit": "km",
        "desired_runs_per_week": 4,
        "current_runs_per_week": 4,
        "session_caps": {
            "conversational_run": 12,
            "long_run": 16,
            "hard_session": 12,
        },
        "requested_hard_sessions_per_week": 1,
        "effort": "medium",
        "recent_training": {
            "last_4_weeks_distance": [36, 38, 39, 40],
            "last_4_weeks_hard_sessions": [1, 1, 1, 1],
            "longest_single_run_last_30_days": 14,
            "continuous_running_weeks": 16,
            "recent_hard_sessions_per_week": 1,
        },
        "availability": {
            "preferred_long_run_day": None,
            "runnable_days": None,
        },
        "race": {
            "exists": False,
            "distance_km": None,
            "date": None,
            "plan_week": None,
        },
        "paces": {
            "anchors_confirmed": True,
            **{key: None for key in pace_keys},
            "source_dates": {key: None for key in pace_keys},
            "source_methods": {key: None for key in pace_keys},
        },
        "hard_history": [],
        "readiness": {
            "answers_confirmed": True,
            "current_pain_changes_gait": False,
            "returning_from_injury": False,
            "current_systemic_illness": False,
            "chest_pain": False,
            "fainting": False,
            "unusual_breathlessness": False,
            "historical_injury_without_current_symptoms": False,
        },
    }


def write_profile(path: Path, profile: dict) -> None:
    path.write_text(json.dumps(profile), encoding="utf-8")


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        text=True,
        capture_output=True,
        check=False,
    )


def test_generator_builds_exactly_twelve_numbered_weeks_from_catalog(tmp_path: Path) -> None:
    profile_path = tmp_path / "profile.json"
    plan_path = tmp_path / "skeleton.json"
    write_profile(profile_path, confirmed_profile())

    result = run(str(PLAN), "--input", str(profile_path), "--output", str(plan_path))

    assert result.returncode == 0, result.stderr
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan["status"] == "complete_12_week_skeleton"
    assert plan["plan_scope"]["week_count"] == 12
    assert [week["week"] for week in plan["weeks"]] == list(range(1, 13))
    assert plan["workout_library"]["selection_source"] == "bundled_workout_catalog"

    catalog = json.loads(
        (SKILL_ROOT / "references" / "workout-catalog.json").read_text(encoding="utf-8")
    )
    catalog_ids = {template["id"] for template in catalog["templates"]}
    selected_ids = [
        slot["selected_template_id"]
        for week in plan["weeks"]
        for slot in week["hard_slots"]
        if slot["selected_template_id"] is not None
    ]
    assert selected_ids
    assert set(selected_ids) <= catalog_ids


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("full_12_week_plan_requested", "full_12_week_plan_requested"),
        ("load_constraints_confirmed", "load_constraints_confirmed"),
        ("recent_quality_history_confirmed", "recent_quality_history_confirmed"),
    ],
)
def test_generator_requires_explicit_plan_confirmations(
    tmp_path: Path, field: str, expected: str
) -> None:
    profile = confirmed_profile()
    profile["planning_preferences"][field] = False
    profile_path = tmp_path / f"missing-{field}.json"
    write_profile(profile_path, profile)

    result = run(str(PLAN), "--input", str(profile_path))

    assert result.returncode == 2
    assert expected in result.stderr


def test_runtime_paths_reject_the_entire_plugin_repository(tmp_path: Path) -> None:
    rejected_input = PLUGIN_ROOT / "AGENTS.md"
    input_result = run(str(PLAN), "--input", str(rejected_input))
    assert input_result.returncode == 2
    assert "entire plugin repository" in input_result.stderr

    profile_path = tmp_path / "profile.json"
    write_profile(profile_path, confirmed_profile())
    rejected_output = PLUGIN_ROOT / f"runtime-plan-{uuid.uuid4().hex}.json"
    output_result = run(
        str(PLAN), "--input", str(profile_path), "--output", str(rejected_output)
    )
    assert output_result.returncode == 2
    assert "entire plugin repository" in output_result.stderr
    assert not rejected_output.exists()

    audit_result = run(
        str(AUDIT),
        "skeleton",
        "--profile",
        str(rejected_input),
        "--plan",
        str(PLUGIN_ROOT / "README.md"),
    )
    assert audit_result.returncode == 2
    assert "entire plugin repository" in audit_result.stderr


def test_bundle_and_generated_skeleton_audits_pass(tmp_path: Path) -> None:
    profile_path = tmp_path / "profile.json"
    plan_path = tmp_path / "skeleton.json"
    write_profile(profile_path, confirmed_profile())
    generated = run(str(PLAN), "--input", str(profile_path), "--output", str(plan_path))
    assert generated.returncode == 0, generated.stderr

    bundle = run(str(AUDIT), "bundle")
    skeleton = run(
        str(AUDIT),
        "skeleton",
        "--profile",
        str(profile_path),
        "--plan",
        str(plan_path),
    )

    assert bundle.returncode == 0, bundle.stdout + bundle.stderr
    assert "PASS bundle" in bundle.stdout
    assert skeleton.returncode == 0, skeleton.stdout + skeleton.stderr
    assert "PASS plan" in skeleton.stdout


def test_skill_contract_is_standalone_namespaced_and_validated_pace_only() -> None:
    skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    input_contract = (SKILL_ROOT / "references" / "input-contract.md").read_text(
        encoding="utf-8"
    )
    pace_rules = (SKILL_ROOT / "references" / "pace-rules.md").read_text(encoding="utf-8")
    output_contract = (SKILL_ROOT / "references" / "output-contract.md").read_text(
        encoding="utf-8"
    )
    agent = (SKILL_ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")

    assert "仅支持 `generate` 和 `audit`" in skill
    assert "不替代或扩展 `coach-init`" in skill
    assert "不要创建十二个现有格式的 `plan/week-*.md`" in skill
    assert "Python 3.11" in skill
    assert "Python 3.10" not in skill
    assert "$running-coach:generate-running-plan" in agent
    assert "full_12_week_plan_requested" in input_contract
    assert "load_constraints_confirmed" in input_contract
    assert "active validated" in input_contract
    assert "domain + surface" in input_contract
    assert "Profile/retro snapshots and provisional candidates" in pace_rules
    assert "does not automatically update" in output_contract


def test_schema_requires_all_explicit_additional_inputs() -> None:
    schema = json.loads(
        (SKILL_ROOT / "references" / "athlete-input.schema.json").read_text(encoding="utf-8")
    )
    required = set(schema["required"])
    assert {"planning_preferences", "availability", "race", "paces", "hard_history"} <= required
    planning_required = set(schema["properties"]["planning_preferences"]["required"])
    assert {
        "full_12_week_plan_requested",
        "primary_goal",
        "plan_start_date",
        "schedule_mode",
        "load_constraints_confirmed",
        "recent_quality_history_confirmed",
    } <= planning_required
