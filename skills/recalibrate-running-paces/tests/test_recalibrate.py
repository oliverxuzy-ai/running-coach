from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import apply_state  # noqa: E402
import calibrate  # noqa: E402


AUDIT_SPEC = importlib.util.spec_from_file_location("recalibrate_pace_audit", SCRIPT_DIR / "audit.py")
assert AUDIT_SPEC is not None and AUDIT_SPEC.loader is not None
pace_audit = importlib.util.module_from_spec(AUDIT_SPEC)
sys.modules[AUDIT_SPEC.name] = pace_audit
AUDIT_SPEC.loader.exec_module(pace_audit)


def outcome(*, completed: bool = True, pacing: str = "stable") -> dict:
    return {
        "completed": completed,
        "protocol_complete": True,
        "pacing": pacing,
        "form": "stable",
        "rpe_scale": "cr10",
        "rpe": 7,
        "expected_rpe_met": True,
        "recovery_24h": "normal",
        "recovery_48h": "normal",
        "pain": False,
        "illness": False,
    }


def comparability() -> dict:
    return {
        "protocol": "same",
        "surface": "same",
        "environment": "comparable",
        "preparation": "comparable",
    }


def base_input() -> dict:
    return {
        "schema_version": calibrate.INPUT_VERSION,
        "mode": "assess",
        "review_date": "2026-01-20",
        "unit": "km",
        "review_domain": "threshold",
        "target_surface": "outdoor",
        "current_anchor": {
            "anchor_type": "lt2",
            "pace_seconds_per_unit": 300,
            "measured_at": "2025-12-01",
            "source_type": "lab_test",
            "protocol_id": "lt2-v1",
            "surface": "outdoor",
            "status": "validated",
        },
        "current_prescription": {
            "pace_seconds_per_unit": 310,
            "status": "validated",
            "validated_at": "2025-12-02",
            "source_anchor_type": "lt2",
        },
        "candidate_prescription": None,
        "readiness": {
            "gait_altering_pain": False,
            "returning_from_injury": False,
            "systemic_illness": False,
            "chest_pain": False,
            "fainting": False,
            "unusual_breathlessness": False,
            "material_training_interruption": False,
            "material_change_since_anchor": False,
            "continuity_changed_at": None,
        },
        "load_context": {"changed_axes": []},
        "evidence": [],
    }


def direct_benchmark() -> dict:
    return {
        "id": "benchmark-1",
        "type": "lab_test",
        "date": "2026-01-10",
        "supports_domain": "threshold",
        "anchor_type": "lt2",
        "pace_seconds_per_unit": 295,
        "raw_result": None,
        "protocol_id": "lt2-v1",
        "surface": "outdoor",
        "prior_comparable_count": 1,
        "personal_typical_error_seconds_per_unit": 1,
        "comparability": comparability(),
        "outcome": outcome(),
    }


def training_session(
    evidence_id: str,
    observed_on: str,
    pace: float | None,
    *,
    completed: bool = True,
    pacing: str = "stable",
) -> dict:
    return {
        "id": evidence_id,
        "type": "comparable_training_session",
        "date": observed_on,
        "supports_domain": "threshold",
        "anchor_type": "none",
        "pace_seconds_per_unit": pace,
        "raw_result": None,
        "protocol_id": "threshold-session-v1",
        "surface": "outdoor",
        "prior_comparable_count": 2,
        "personal_typical_error_seconds_per_unit": None,
        "comparability": comparability(),
        "outcome": outcome(completed=completed, pacing=pacing),
    }


def candidate(
    pace: float,
    basis: str,
    source_ids: list[str],
    *,
    started_at: str | None = None,
) -> dict:
    return {
        "pace_seconds_per_unit": pace,
        "basis": basis,
        "source_evidence_ids": source_ids,
        "rollback_pace_seconds_per_unit": 310,
        "provisional_started_at": started_at,
    }


def evaluated(raw: dict) -> dict:
    return calibrate.evaluate(calibrate.validate_input(copy.deepcopy(raw)))


def provisional_result() -> dict:
    raw = base_input()
    raw["candidate_prescription"] = candidate(305, "direct_benchmark", ["benchmark-1"])
    raw["evidence"] = [direct_benchmark()]
    return evaluated(raw)


def validation_input(*, reaction: str = "green", pace: float = 305) -> dict:
    raw = base_input()
    raw["mode"] = "validate"
    raw["candidate_prescription"] = candidate(
        305,
        "direct_benchmark",
        ["benchmark-1"],
        started_at="2026-01-10",
    )
    raw["load_context"]["changed_axes"] = ["pace"]
    if reaction == "red":
        raw["evidence"] = [
            training_session("trial-1", "2026-01-15", pace, completed=False, pacing="significant_fade")
        ]
    else:
        raw["evidence"] = [training_session("trial-1", "2026-01-15", pace)]
    return raw


def empty_state() -> dict:
    return {
        "schema_version": apply_state.STATE_VERSION,
        "revision": 0,
        "updated_on": None,
        "records": [],
    }


def test_hold_keeps_validated_handoff() -> None:
    result = evaluated(base_input())
    assert result["decision"] == "HOLD"
    assert result["generator_handoff"]["ready"] is True
    assert result["generator_handoff"]["patch"]["pace_seconds_per_unit"] == 310


def test_direct_assess_creates_provisional_but_hands_off_old_validated_pace() -> None:
    result = provisional_result()
    assert result["decision"] == "PROVISIONAL"
    assert result["training_prescription"]["candidate_pace_seconds_per_unit"] == 305
    assert result["training_prescription"]["resulting_pace_seconds_per_unit"] == 310
    assert result["generator_handoff"] == {
        "ready": True,
        "reason": "active_validated_prescription_while_candidate_provisional",
        "patch": {
            "review_domain": "threshold",
            "unit": "km",
            "pace_seconds_per_unit": 310,
            "status": "validated",
            "source_anchor_type": "lt2",
            "validated_at": "2025-12-02",
            "surface": "outdoor",
        },
    }


def test_validate_green_activates_candidate() -> None:
    result = evaluated(validation_input())
    assert result["decision"] == "VALIDATED"
    assert result["training_prescription"]["resulting_pace_seconds_per_unit"] == 305
    assert result["generator_handoff"]["patch"]["pace_seconds_per_unit"] == 305


def test_validate_yellow_remains_provisional_and_keeps_old_handoff() -> None:
    result = evaluated(validation_input(pace=308))
    assert result["decision"] == "PROVISIONAL"
    assert "trial_pace_mismatch" in result["evidence_summary"]["assessments"][0]["reasons"]
    assert result["generator_handoff"]["ready"] is True
    assert result["generator_handoff"]["patch"]["pace_seconds_per_unit"] == 310


def test_validate_red_rolls_back_only_reviewed_domain() -> None:
    result = evaluated(validation_input(reaction="red"))
    assert result["decision"] == "ROLLED_BACK"
    assert result["training_prescription"]["resulting_pace_seconds_per_unit"] == 310
    assert "provisional_trial_red_reaction" in result["warnings"]
    assert "pace_10k" in result["unaffected_domains"]


def test_material_interruption_without_fresh_benchmark_marks_stale() -> None:
    raw = base_input()
    raw["readiness"]["material_training_interruption"] = True
    raw["readiness"]["continuity_changed_at"] = "2026-01-05"
    result = evaluated(raw)
    assert result["decision"] == "STALE"
    assert result["generator_handoff"]["ready"] is False


def test_training_trend_null_paces_cannot_be_green_or_support_candidate() -> None:
    raw = base_input()
    raw["candidate_prescription"] = candidate(300, "training_trend", ["s1", "s2", "s3"])
    raw["evidence"] = [
        training_session("s1", "2026-01-18", None),
        training_session("s2", "2026-01-16", None),
        training_session("s3", "2026-01-14", None),
    ]
    result = evaluated(raw)
    assert result["decision"] == "HOLD"
    assert result["evidence_summary"]["reaction_counts"]["GREEN"] == 0
    assert all(
        "work_segment_pace_missing" in assessment["reasons"]
        for assessment in result["evidence_summary"]["assessments"]
    )


def test_training_trend_green_paces_must_actually_support_candidate() -> None:
    raw = base_input()
    raw["candidate_prescription"] = candidate(250, "training_trend", ["s1", "s2", "s3"])
    raw["evidence"] = [
        training_session("s1", "2026-01-18", 300),
        training_session("s2", "2026-01-16", 300),
        training_session("s3", "2026-01-14", 300),
    ]
    result = evaluated(raw)
    assert result["evidence_summary"]["reaction_counts"]["GREEN"] == 3
    assert result["decision"] == "HOLD"
    assert "training_trend_needs_three_green_of_latest_five" in result["warnings"]


def test_training_trend_matching_numeric_paces_create_provisional() -> None:
    raw = base_input()
    raw["candidate_prescription"] = candidate(300, "training_trend", ["s1", "s2", "s3"])
    raw["evidence"] = [
        training_session("s1", "2026-01-18", 300),
        training_session("s2", "2026-01-16", 299),
        training_session("s3", "2026-01-14", 300),
    ]
    assert evaluated(raw)["decision"] == "PROVISIONAL"


def test_surface_mismatch_cannot_support_candidate() -> None:
    raw = base_input()
    benchmark = direct_benchmark()
    benchmark["surface"] = "treadmill"
    raw["candidate_prescription"] = candidate(305, "direct_benchmark", ["benchmark-1"])
    raw["evidence"] = [benchmark]
    result = evaluated(raw)
    assert result["decision"] == "HOLD"
    assert "surface_mismatch" in result["evidence_summary"]["assessments"][0]["reasons"]


def test_cross_domain_evidence_cannot_support_candidate() -> None:
    raw = base_input()
    benchmark = direct_benchmark()
    benchmark.update(
        {
            "supports_domain": "pace_10k",
            "anchor_type": "pace_10k",
            "type": "race",
            "protocol_id": None,
        }
    )
    raw["candidate_prescription"] = candidate(305, "direct_benchmark", ["benchmark-1"])
    raw["evidence"] = [benchmark]
    result = evaluated(raw)
    assert result["decision"] == "HOLD"
    assert "cross_domain" in result["evidence_summary"]["assessments"][0]["reasons"]


def test_state_transitions_provisional_to_validated_and_rollback() -> None:
    proposed = apply_state.transition_state(empty_state(), provisional_result())
    record = proposed["records"][0]
    assert proposed["revision"] == 1
    assert record["active_validated"]["pace_seconds_per_unit"] == 310
    assert record["provisional"]["pace_seconds_per_unit"] == 305
    assert record["rollback"]["pace_seconds_per_unit"] == 310

    activated = apply_state.transition_state(proposed, evaluated(validation_input()))
    active_record = activated["records"][0]
    assert activated["revision"] == 2
    assert active_record["active_validated"]["pace_seconds_per_unit"] == 305
    assert active_record["provisional"] is None
    assert active_record["rollback"]["pace_seconds_per_unit"] == 310

    rolled_back = apply_state.transition_state(proposed, evaluated(validation_input(reaction="red")))
    rollback_record = rolled_back["records"][0]
    assert rollback_record["active_validated"]["pace_seconds_per_unit"] == 310
    assert rollback_record["provisional"] is None


def test_state_rejects_validate_result_without_persisted_candidate() -> None:
    with pytest.raises(apply_state.PaceStateError, match="existing provisional state"):
        apply_state.transition_state(empty_state(), evaluated(validation_input()))


def test_state_rejects_result_built_from_stale_active_prescription() -> None:
    proposed = apply_state.transition_state(empty_state(), provisional_result())
    activated = apply_state.transition_state(proposed, evaluated(validation_input()))
    with pytest.raises(apply_state.PaceStateError, match="current active validated prescription"):
        apply_state.transition_state(activated, evaluated(base_input()))


def test_apply_state_is_atomic_and_revision_guarded(tmp_path: Path) -> None:
    state_path = tmp_path / "athlete" / "pace-state.json"
    result_path = tmp_path / "runtime" / "result.json"
    result_path.parent.mkdir(parents=True)
    result_path.write_text(json.dumps(provisional_result()), encoding="utf-8")

    applied = apply_state.apply_result(state_path, result_path, expected_revision=0)
    assert applied["revision"] == 1
    assert json.loads(state_path.read_text(encoding="utf-8")) == applied
    assert not list(state_path.parent.glob(f".{state_path.name}.*.tmp"))

    with pytest.raises(apply_state.PaceStateError, match="revision mismatch"):
        apply_state.apply_result(state_path, result_path, expected_revision=0)


def test_result_audit_accepts_provisional_active_handoff(tmp_path: Path) -> None:
    raw = base_input()
    raw["candidate_prescription"] = candidate(305, "direct_benchmark", ["benchmark-1"])
    raw["evidence"] = [direct_benchmark()]
    result = evaluated(raw)
    input_path = tmp_path / "input.json"
    result_path = tmp_path / "result.json"
    input_path.write_text(json.dumps(raw), encoding="utf-8")
    result_path.write_text(json.dumps(result), encoding="utf-8")
    assert pace_audit.audit_result(input_path, result_path).passed


def test_runtime_paths_inside_plugin_are_rejected(tmp_path: Path) -> None:
    result_path = tmp_path / "result.json"
    result_path.write_text(json.dumps(provisional_result()), encoding="utf-8")
    forbidden_state = Path(__file__).resolve().parents[1] / "forbidden-state.json"
    with pytest.raises(apply_state.PaceStateError, match="outside the plugin repository"):
        apply_state.apply_result(forbidden_state, result_path, expected_revision=0)


def test_calibrator_rejects_runtime_output_anywhere_in_plugin(tmp_path: Path) -> None:
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(base_input()), encoding="utf-8")
    forbidden_output = Path(__file__).resolve().parents[1] / "forbidden-result.json"
    assert calibrate.main(["--input", str(input_path), "--output", str(forbidden_output)]) == 2
    assert not forbidden_output.exists()
