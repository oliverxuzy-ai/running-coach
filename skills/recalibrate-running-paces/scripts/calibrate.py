#!/usr/bin/env python3
"""Evaluate benchmark and same-domain training evidence for pace recalibration."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any


SKILL_ROOT = Path(__file__).resolve().parents[1]


def _find_plugin_root() -> Path:
    """Return the enclosing dual-host plugin root when the skill is installed in one."""
    for candidate in (SKILL_ROOT, *SKILL_ROOT.parents):
        if (candidate / ".codex-plugin" / "plugin.json").is_file() or (
            candidate / ".claude-plugin" / "plugin.json"
        ).is_file():
            return candidate
    return SKILL_ROOT


PLUGIN_ROOT = _find_plugin_root()
INPUT_VERSION = "running-pace-calibration-input.v1"
OUTPUT_VERSION = "running-pace-calibration-output.v1"
METRES_PER_MILE = 1609.344

DOMAINS = (
    "short_interval",
    "threshold",
    "pace_10k",
    "pace_hm",
    "rolling",
    "steady",
    "conversational",
)
SURFACES = {"outdoor", "track", "treadmill", "unknown"}
TARGET_SURFACES = {"outdoor", "track", "treadmill"}
ANCHOR_TYPES = {
    "pace_3k",
    "pace_5k",
    "pace_10k",
    "pace_hm",
    "lt1",
    "lt2",
    "mlss",
    "critical_speed",
    "vt1",
    "vt2",
    "field_threshold_30min",
    "device_threshold",
    "none",
}
PRESCRIPTION_SOURCES = ANCHOR_TYPES | {"same_domain_training"}
ANCHOR_DOMAINS = {
    "pace_3k": {"short_interval"},
    "pace_5k": {"short_interval"},
    "pace_10k": {"pace_10k"},
    "pace_hm": {"pace_hm"},
    "lt1": {"steady"},
    "vt1": {"steady"},
    "lt2": {"threshold"},
    "mlss": {"threshold"},
    "critical_speed": {"threshold"},
    "vt2": {"threshold"},
    "field_threshold_30min": {"threshold"},
    "device_threshold": {"threshold"},
    "none": set(),
}
EVIDENCE_TYPES = {
    "race",
    "standardized_time_trial",
    "lab_test",
    "field_test",
    "comparable_training_session",
    "adjacent_distance_estimate",
    "device_estimate",
    "goal_time",
}
SOURCE_TYPES = EVIDENCE_TYPES | {"none"}
DIRECT_TYPES = {"race", "standardized_time_trial", "lab_test", "field_test"}
INDIRECT_TYPES = {"adjacent_distance_estimate", "device_estimate"}
TRAINING_TYPE = "comparable_training_session"
LOAD_AXES = {"pace", "quality_volume", "density", "frequency", "weekly_volume"}
SAFETY_FIELDS = (
    "gait_altering_pain",
    "returning_from_injury",
    "systemic_illness",
    "chest_pain",
    "fainting",
    "unusual_breathlessness",
)
PERFORMANCE_ANCHORS = {"pace_3k", "pace_5k", "pace_10k", "pace_hm"}
LAB_ANCHORS = {"lt1", "lt2", "mlss", "critical_speed", "vt1", "vt2"}
FIELD_ANCHORS = {"field_threshold_30min", "critical_speed"}


class CalibrationInputError(ValueError):
    """Raised when a runtime calibration input is unsafe or malformed."""


def is_inside_plugin(path: Path) -> bool:
    try:
        path.resolve().relative_to(PLUGIN_ROOT.resolve())
        return True
    except ValueError:
        return False


def is_inside_skill(path: Path) -> bool:
    """Compatibility helper for callers that only need the narrower bundle check."""
    try:
        path.resolve().relative_to(SKILL_ROOT.resolve())
        return True
    except ValueError:
        return False


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CalibrationInputError(f"File not found: {path}") from exc
    except (OSError, UnicodeError) as exc:
        raise CalibrationInputError(f"Cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CalibrationInputError(f"Invalid JSON in {path}: {exc}") from exc


def finite_number(value: Any) -> bool:
    return type(value) in {int, float} and math.isfinite(value)


def require_object(value: Any, path: str, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CalibrationInputError(f"{path} must be an object")
    actual = set(value)
    missing = sorted(keys - actual)
    extra = sorted(actual - keys)
    if missing:
        raise CalibrationInputError(f"{path} missing fields: {', '.join(missing)}")
    if extra:
        raise CalibrationInputError(f"{path} has unknown fields: {', '.join(extra)}")
    return value


def require_enum(value: Any, allowed: set[str] | tuple[str, ...], path: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        choices = ", ".join(sorted(allowed))
        raise CalibrationInputError(f"{path} must be one of: {choices}")
    return value


def require_bool(value: Any, path: str) -> bool:
    if type(value) is not bool:
        raise CalibrationInputError(f"{path} must be boolean")
    return value


def require_string(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise CalibrationInputError(f"{path} must be a non-empty string of at most 120 characters")
    return value


def require_date(value: Any, path: str) -> date:
    if not isinstance(value, str):
        raise CalibrationInputError(f"{path} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise CalibrationInputError(f"{path} must be an ISO date") from exc
    if value != parsed.isoformat():
        raise CalibrationInputError(f"{path} must use YYYY-MM-DD")
    return parsed


def require_nullable_date(value: Any, path: str) -> date | None:
    if value is None:
        return None
    return require_date(value, path)


def require_pace(value: Any, path: str, nullable: bool = False) -> float | None:
    if value is None and nullable:
        return None
    if not finite_number(value) or float(value) <= 0:
        suffix = " or null" if nullable else ""
        raise CalibrationInputError(f"{path} must be a positive finite number{suffix}")
    return float(value)


def validate_anchor(raw: Any, review_date: date) -> None:
    keys = {
        "anchor_type",
        "pace_seconds_per_unit",
        "measured_at",
        "source_type",
        "protocol_id",
        "surface",
        "status",
    }
    anchor = require_object(raw, "current_anchor", keys)
    anchor_type = require_enum(anchor["anchor_type"], ANCHOR_TYPES, "current_anchor.anchor_type")
    pace = require_pace(anchor["pace_seconds_per_unit"], "current_anchor.pace_seconds_per_unit", True)
    measured = require_nullable_date(anchor["measured_at"], "current_anchor.measured_at")
    source_type = require_enum(anchor["source_type"], SOURCE_TYPES, "current_anchor.source_type")
    protocol = anchor["protocol_id"]
    if protocol is not None:
        require_string(protocol, "current_anchor.protocol_id")
    require_enum(anchor["surface"], SURFACES, "current_anchor.surface")
    status = require_enum(
        anchor["status"],
        {"validated", "provisional", "stale", "none"},
        "current_anchor.status",
    )
    if measured is not None and measured > review_date:
        raise CalibrationInputError("current_anchor.measured_at cannot be after review_date")
    if status == "none":
        if pace is not None or measured is not None or anchor_type != "none" or source_type != "none":
            raise CalibrationInputError("current_anchor with status none must not contain an anchor value")
    else:
        if pace is None or measured is None or anchor_type == "none" or source_type == "none":
            raise CalibrationInputError("a non-empty current_anchor needs pace, date, type, and source")
    if anchor_type in {"lt1", "lt2", "mlss", "critical_speed", "vt1", "vt2", "field_threshold_30min"}:
        if status != "none" and protocol is None:
            raise CalibrationInputError("a threshold anchor requires current_anchor.protocol_id")
    if status != "none":
        if source_type in {"race", "standardized_time_trial"} and anchor_type not in PERFORMANCE_ANCHORS:
            raise CalibrationInputError("race/time-trial anchors must retain a distance-performance definition")
        if source_type == "lab_test" and anchor_type not in LAB_ANCHORS:
            raise CalibrationInputError("lab_test anchor_type must retain its named laboratory construct")
        if source_type == "field_test" and anchor_type not in FIELD_ANCHORS:
            raise CalibrationInputError("field_test anchor_type must retain its named field-test construct")
        if source_type == "comparable_training_session" and anchor_type not in PERFORMANCE_ANCHORS:
            raise CalibrationInputError("training sessions cannot be relabeled as a physiological threshold")
        if source_type == "goal_time":
            raise CalibrationInputError("goal time cannot be a current capability anchor")
        if status == "validated" and source_type in {"device_estimate", "adjacent_distance_estimate"}:
            raise CalibrationInputError("indirect estimates cannot be validated capability anchors")
        if status == "validated" and anchor_type == "device_threshold":
            raise CalibrationInputError("device_threshold capability must remain provisional")


def validate_prescription(raw: Any, review_date: date) -> None:
    keys = {"pace_seconds_per_unit", "status", "validated_at", "source_anchor_type"}
    item = require_object(raw, "current_prescription", keys)
    pace = require_pace(item["pace_seconds_per_unit"], "current_prescription.pace_seconds_per_unit", True)
    status = require_enum(
        item["status"],
        {"validated", "provisional", "stale", "none"},
        "current_prescription.status",
    )
    validated_at = require_nullable_date(item["validated_at"], "current_prescription.validated_at")
    anchor_type = require_enum(
        item["source_anchor_type"], PRESCRIPTION_SOURCES, "current_prescription.source_anchor_type"
    )
    if validated_at is not None and validated_at > review_date:
        raise CalibrationInputError("current_prescription.validated_at cannot be after review_date")
    if status == "none":
        if pace is not None or validated_at is not None or anchor_type != "none":
            raise CalibrationInputError("current_prescription with status none must be empty")
    elif status in {"validated", "provisional"}:
        if pace is None:
            raise CalibrationInputError("an active current_prescription requires a numeric pace")
        if anchor_type == "none":
            raise CalibrationInputError("an active current_prescription requires source_anchor_type")
        if status == "validated" and validated_at is None:
            raise CalibrationInputError("a validated current_prescription requires validated_at")


def validate_candidate(raw: Any, review_date: date, mode: str) -> None:
    if raw is None:
        if mode == "validate":
            raise CalibrationInputError("candidate_prescription is required in validate mode")
        return
    keys = {
        "pace_seconds_per_unit",
        "basis",
        "source_evidence_ids",
        "rollback_pace_seconds_per_unit",
        "provisional_started_at",
    }
    item = require_object(raw, "candidate_prescription", keys)
    require_pace(item["pace_seconds_per_unit"], "candidate_prescription.pace_seconds_per_unit")
    require_enum(
        item["basis"],
        {"direct_benchmark", "training_trend", "adjacent_estimate", "device_estimate", "coach_judgment"},
        "candidate_prescription.basis",
    )
    ids = item["source_evidence_ids"]
    if not isinstance(ids, list) or not ids:
        raise CalibrationInputError("candidate_prescription.source_evidence_ids must be a non-empty list")
    checked_ids = [require_string(item_id, "candidate_prescription.source_evidence_ids[]") for item_id in ids]
    if len(set(checked_ids)) != len(checked_ids):
        raise CalibrationInputError("candidate_prescription.source_evidence_ids must be unique")
    require_pace(
        item["rollback_pace_seconds_per_unit"],
        "candidate_prescription.rollback_pace_seconds_per_unit",
        True,
    )
    started = require_nullable_date(item["provisional_started_at"], "candidate_prescription.provisional_started_at")
    if started is not None and started > review_date:
        raise CalibrationInputError("candidate_prescription.provisional_started_at cannot be after review_date")
    if mode == "validate" and started is None:
        raise CalibrationInputError("validate mode requires candidate_prescription.provisional_started_at")


def validate_readiness(raw: Any, review_date: date) -> None:
    keys = set(SAFETY_FIELDS) | {
        "material_training_interruption",
        "material_change_since_anchor",
        "continuity_changed_at",
    }
    item = require_object(raw, "readiness", keys)
    for key in keys - {"continuity_changed_at"}:
        require_bool(item[key], f"readiness.{key}")
    changed_at = require_nullable_date(item["continuity_changed_at"], "readiness.continuity_changed_at")
    if changed_at is not None and changed_at > review_date:
        raise CalibrationInputError("readiness.continuity_changed_at cannot be after review_date")
    continuity_broken = item["material_training_interruption"] or item["material_change_since_anchor"]
    if continuity_broken and changed_at is None:
        raise CalibrationInputError("material continuity changes require readiness.continuity_changed_at")


def validate_load_context(raw: Any) -> None:
    item = require_object(raw, "load_context", {"changed_axes"})
    axes = item["changed_axes"]
    if not isinstance(axes, list):
        raise CalibrationInputError("load_context.changed_axes must be a list")
    for axis in axes:
        require_enum(axis, LOAD_AXES, "load_context.changed_axes[]")
    if len(set(axes)) != len(axes):
        raise CalibrationInputError("load_context.changed_axes must be unique")


def validate_evidence_item(raw: Any, index: int, review_date: date, unit: str) -> None:
    base = f"evidence[{index}]"
    keys = {
        "id",
        "type",
        "date",
        "supports_domain",
        "anchor_type",
        "pace_seconds_per_unit",
        "raw_result",
        "protocol_id",
        "surface",
        "prior_comparable_count",
        "personal_typical_error_seconds_per_unit",
        "comparability",
        "outcome",
    }
    item = require_object(raw, base, keys)
    require_string(item["id"], f"{base}.id")
    evidence_type = require_enum(item["type"], EVIDENCE_TYPES, f"{base}.type")
    observed = require_date(item["date"], f"{base}.date")
    if observed > review_date:
        raise CalibrationInputError(f"{base}.date cannot be after review_date")
    require_enum(item["supports_domain"], DOMAINS, f"{base}.supports_domain")
    anchor_type = require_enum(item["anchor_type"], ANCHOR_TYPES, f"{base}.anchor_type")
    pace = require_pace(item["pace_seconds_per_unit"], f"{base}.pace_seconds_per_unit", True)
    raw_result = item["raw_result"]
    if raw_result is not None:
        result = require_object(
            raw_result,
            f"{base}.raw_result",
            {"distance", "distance_unit", "elapsed_seconds"},
        )
        distance = require_pace(result["distance"], f"{base}.raw_result.distance")
        distance_unit = require_enum(
            result["distance_unit"], {"m", "km", "mile"}, f"{base}.raw_result.distance_unit"
        )
        elapsed = require_pace(result["elapsed_seconds"], f"{base}.raw_result.elapsed_seconds")
        distance_m = distance
        if distance_unit == "km":
            distance_m = distance * 1000.0
        elif distance_unit == "mile":
            distance_m = distance * METRES_PER_MILE
        units_completed = distance_m / (1000.0 if unit == "km" else METRES_PER_MILE)
        computed_pace = elapsed / units_completed
        if pace is not None and abs(pace - computed_pace) > 1.0:
            raise CalibrationInputError(
                f"{base}.pace_seconds_per_unit conflicts with raw_result by more than 1 second per {unit}"
            )
        if pace is None:
            pace = computed_pace
            item["pace_seconds_per_unit"] = computed_pace
    protocol = item["protocol_id"]
    if protocol is not None:
        require_string(protocol, f"{base}.protocol_id")
    require_enum(item["surface"], SURFACES, f"{base}.surface")
    count = item["prior_comparable_count"]
    if type(count) is not int or count < 0:
        raise CalibrationInputError(f"{base}.prior_comparable_count must be a non-negative integer")
    typical_error = item["personal_typical_error_seconds_per_unit"]
    if typical_error is not None and (not finite_number(typical_error) or float(typical_error) < 0):
        raise CalibrationInputError(
            f"{base}.personal_typical_error_seconds_per_unit must be non-negative or null"
        )

    comp = require_object(
        item["comparability"],
        f"{base}.comparability",
        {"protocol", "surface", "environment", "preparation"},
    )
    require_enum(comp["protocol"], {"same", "comparable", "different", "unknown"}, f"{base}.comparability.protocol")
    require_enum(comp["surface"], {"same", "comparable", "different", "unknown"}, f"{base}.comparability.surface")
    require_enum(comp["environment"], {"comparable", "confounded", "unknown"}, f"{base}.comparability.environment")
    require_enum(comp["preparation"], {"comparable", "confounded", "unknown"}, f"{base}.comparability.preparation")

    outcome = require_object(
        item["outcome"],
        f"{base}.outcome",
        {
            "completed",
            "protocol_complete",
            "pacing",
            "form",
            "rpe_scale",
            "rpe",
            "expected_rpe_met",
            "recovery_24h",
            "recovery_48h",
            "pain",
            "illness",
        },
    )
    for key in ("completed", "protocol_complete", "expected_rpe_met"):
        if outcome[key] is not None:
            require_bool(outcome[key], f"{base}.outcome.{key}")
    require_enum(
        outcome["pacing"],
        {"stable", "planned_fade", "mild_unplanned_fade", "significant_fade", "unknown"},
        f"{base}.outcome.pacing",
    )
    require_enum(outcome["form"], {"stable", "deteriorated", "unknown"}, f"{base}.outcome.form")
    scale = outcome["rpe_scale"]
    if scale is not None:
        require_enum(scale, {"cr10", "borg_6_20", "other"}, f"{base}.outcome.rpe_scale")
    rpe = outcome["rpe"]
    if rpe is not None and not finite_number(rpe):
        raise CalibrationInputError(f"{base}.outcome.rpe must be finite or null")
    if scale is None and rpe is not None:
        raise CalibrationInputError(f"{base}.outcome.rpe_scale is required when rpe is present")
    if scale == "cr10" and rpe is not None and not 0 <= float(rpe) <= 10:
        raise CalibrationInputError(f"{base}.outcome.rpe must be 0-10 for CR10")
    if scale == "borg_6_20" and rpe is not None and not 6 <= float(rpe) <= 20:
        raise CalibrationInputError(f"{base}.outcome.rpe must be 6-20 for Borg 6-20")
    if scale == "other" and rpe is not None and not 0 <= float(rpe) <= 20:
        raise CalibrationInputError(f"{base}.outcome.rpe must be 0-20 for other scales")
    require_enum(outcome["recovery_24h"], {"normal", "delayed", "unknown"}, f"{base}.outcome.recovery_24h")
    require_enum(outcome["recovery_48h"], {"normal", "delayed", "unknown"}, f"{base}.outcome.recovery_48h")
    if outcome["pain"] is not None:
        require_bool(outcome["pain"], f"{base}.outcome.pain")
    if outcome["illness"] is not None:
        require_bool(outcome["illness"], f"{base}.outcome.illness")

    if evidence_type in DIRECT_TYPES and (pace is None or anchor_type == "none"):
        raise CalibrationInputError(f"{base}: direct benchmark requires a pace and anchor_type")
    if evidence_type in {"race", "standardized_time_trial"} and anchor_type not in PERFORMANCE_ANCHORS:
        raise CalibrationInputError(f"{base}: race/time-trial evidence requires a distance-performance anchor_type")
    if evidence_type == "lab_test" and anchor_type not in LAB_ANCHORS:
        raise CalibrationInputError(f"{base}: lab_test evidence requires an explicit laboratory construct")
    if evidence_type == "field_test" and anchor_type not in FIELD_ANCHORS:
        raise CalibrationInputError(f"{base}: field_test evidence requires an explicit field-test construct")
    threshold_types = {"lt1", "lt2", "mlss", "critical_speed", "vt1", "vt2", "field_threshold_30min"}
    if anchor_type in threshold_types and protocol is None:
        raise CalibrationInputError(f"{base}: threshold evidence requires protocol_id")


def validate_input(data: Any) -> dict[str, Any]:
    keys = {
        "schema_version",
        "mode",
        "review_date",
        "unit",
        "review_domain",
        "target_surface",
        "current_anchor",
        "current_prescription",
        "candidate_prescription",
        "readiness",
        "load_context",
        "evidence",
    }
    root = require_object(data, "input", keys)
    if root["schema_version"] != INPUT_VERSION:
        raise CalibrationInputError(f"schema_version must be {INPUT_VERSION}")
    mode = require_enum(root["mode"], {"assess", "validate"}, "mode")
    reviewed = require_date(root["review_date"], "review_date")
    require_enum(root["unit"], {"km", "mile"}, "unit")
    domain = require_enum(root["review_domain"], DOMAINS, "review_domain")
    require_enum(root["target_surface"], TARGET_SURFACES, "target_surface")
    validate_anchor(root["current_anchor"], reviewed)
    validate_prescription(root["current_prescription"], reviewed)
    validate_candidate(root["candidate_prescription"], reviewed, mode)
    validate_readiness(root["readiness"], reviewed)
    validate_load_context(root["load_context"])
    if domain != "conversational":
        current_anchor_type = root["current_anchor"]["anchor_type"]
        if current_anchor_type != "none" and domain not in ANCHOR_DOMAINS[current_anchor_type]:
            raise CalibrationInputError("current_anchor.anchor_type does not support review_domain")
        prescription_anchor = root["current_prescription"]["source_anchor_type"]
        if (
            prescription_anchor not in {"none", "same_domain_training"}
            and domain not in ANCHOR_DOMAINS[prescription_anchor]
        ):
            raise CalibrationInputError("current_prescription.source_anchor_type does not support review_domain")
    evidence = root["evidence"]
    if not isinstance(evidence, list):
        raise CalibrationInputError("evidence must be a list")
    for index, item in enumerate(evidence):
        validate_evidence_item(item, index, reviewed, root["unit"])
    ids = [item["id"] for item in evidence]
    if len(set(ids)) != len(ids):
        raise CalibrationInputError("evidence IDs must be unique")

    candidate = root["candidate_prescription"]
    if candidate is not None and domain != "conversational":
        active = root["current_prescription"]["pace_seconds_per_unit"]
        if active is not None and math.isclose(candidate["pace_seconds_per_unit"], active, abs_tol=1e-9):
            raise CalibrationInputError("candidate pace must differ from the current prescription")
        if mode == "assess":
            missing_sources = sorted(set(candidate["source_evidence_ids"]) - set(ids))
            if missing_sources:
                raise CalibrationInputError(
                    "candidate source IDs are missing from assess evidence: " + ", ".join(missing_sources)
                )
        else:
            overlap = sorted(set(candidate["source_evidence_ids"]) & set(ids))
            if overlap:
                raise CalibrationInputError(
                    "validate evidence must not reuse proposal source IDs: " + ", ".join(overlap)
                )
            started = date.fromisoformat(candidate["provisional_started_at"])
            old = [item["id"] for item in evidence if date.fromisoformat(item["date"]) <= started]
            if old:
                raise CalibrationInputError(
                    "validate evidence must be after provisional_started_at: " + ", ".join(sorted(old))
                )
        rollback = candidate["rollback_pace_seconds_per_unit"]
        current = root["current_prescription"]
        if current["status"] == "validated" and current["pace_seconds_per_unit"] is not None:
            if rollback is None or not math.isclose(rollback, current["pace_seconds_per_unit"], abs_tol=1e-6):
                raise CalibrationInputError("candidate rollback pace must match the current validated prescription")

    if mode == "validate" and root["current_prescription"]["status"] == "provisional":
        raise CalibrationInputError("validate mode must preserve the prior validated prescription as current_prescription")
    return root


def surface_compatible(evidence_surface: str, target_surface: str, declared: str) -> bool:
    if evidence_surface == target_surface:
        return True
    if evidence_surface == "unknown":
        return False
    if "treadmill" in {evidence_surface, target_surface}:
        return False
    return declared == "comparable"


def assess_evidence(item: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    assessment = {
        "id": item["id"],
        "disposition": "rejected",
        "reaction": "NOT_APPLICABLE",
        "reasons": reasons,
    }
    domain = data["review_domain"]
    evidence_type = item["type"]
    comp = item["comparability"]
    outcome = item["outcome"]

    if item["supports_domain"] != domain:
        reasons.append("cross_domain")
        return assessment
    if evidence_type not in {TRAINING_TYPE, "adjacent_distance_estimate"} and item["anchor_type"] != "none":
        if domain not in ANCHOR_DOMAINS[item["anchor_type"]]:
            reasons.append("anchor_domain_mismatch")
            return assessment
    if evidence_type == "goal_time":
        reasons.append("goal_is_not_current_ability")
        return assessment
    if evidence_type in (DIRECT_TYPES | {TRAINING_TYPE}) and (
        outcome["pain"] is True or outcome["illness"] is True
    ):
        assessment["disposition"] = "used" if evidence_type == TRAINING_TYPE else "supporting"
        assessment["reaction"] = "RED"
        reasons.append("pain_or_illness_in_evidence")
        return assessment
    if evidence_type == TRAINING_TYPE and data["mode"] == "validate":
        candidate = data["candidate_prescription"]
        candidate_pace = candidate["pace_seconds_per_unit"] if candidate is not None else None
        trial_pace = item["pace_seconds_per_unit"]
        pace_matches = (
            candidate_pace is not None
            and trial_pace is not None
            and abs(trial_pace - candidate_pace) <= 1.0
        )
        if not pace_matches:
            assessment["disposition"] = "supporting"
            assessment["reaction"] = "YELLOW"
            reasons.append("trial_pace_mismatch")
            return assessment
        clear_failure = (
            outcome["completed"] is False
            or outcome["pacing"] == "significant_fade"
            or outcome["form"] == "deteriorated"
        )
        if clear_failure:
            assessment["disposition"] = "used"
            assessment["reaction"] = "RED"
            reasons.append("failed_training_reaction")
            return assessment
    if comp["protocol"] == "different":
        reasons.append("protocol_mismatch")
        return assessment
    if comp["surface"] == "different":
        reasons.append("surface_mismatch")
        return assessment
    if not surface_compatible(item["surface"], data["target_surface"], comp["surface"]):
        if item["surface"] == "unknown":
            assessment["disposition"] = "supporting"
            assessment["reaction"] = "YELLOW"
            reasons.append("surface_unknown")
        else:
            reasons.append("surface_mismatch")
        return assessment

    current = data["current_anchor"]
    if (
        evidence_type in DIRECT_TYPES
        and current["status"] != "none"
        and item["anchor_type"] != current["anchor_type"]
    ):
        assessment["disposition"] = "supporting"
        reasons.append("different_anchor_definition")
        return assessment
    threshold_anchor = item["anchor_type"] in {
        "lt1", "lt2", "mlss", "critical_speed", "vt1", "vt2", "field_threshold_30min"
    }
    if (
        threshold_anchor
        and current["status"] != "none"
        and current["anchor_type"] == item["anchor_type"]
        and current["protocol_id"] is not None
        and item["protocol_id"] != current["protocol_id"]
    ):
        reasons.append("threshold_protocol_mismatch")
        return assessment

    if evidence_type in INDIRECT_TYPES:
        assessment["disposition"] = "supporting"
        reasons.append("candidate_only_source")
        return assessment

    context_unknown = (
        comp["protocol"] == "unknown"
        or comp["surface"] == "unknown"
        or comp["environment"] == "unknown"
        or comp["preparation"] == "unknown"
    )
    context_confounded = comp["environment"] == "confounded" or comp["preparation"] == "confounded"

    if evidence_type == TRAINING_TYPE:
        red = (
            outcome["pain"] is True
            or outcome["illness"] is True
            or outcome["completed"] is False
            or outcome["pacing"] == "significant_fade"
            or outcome["form"] == "deteriorated"
        )
        if red:
            assessment["disposition"] = "used"
            assessment["reaction"] = "RED"
            if outcome["pain"] is True or outcome["illness"] is True:
                reasons.append("pain_or_illness_in_training_reaction")
            else:
                reasons.append("failed_training_reaction")
            return assessment
        green = (
            not context_unknown
            and not context_confounded
            and item["pace_seconds_per_unit"] is not None
            and outcome["completed"] is True
            and outcome["expected_rpe_met"] is True
            and outcome["pacing"] in {"stable", "planned_fade"}
            and outcome["form"] == "stable"
            and outcome["rpe_scale"] is not None
            and outcome["rpe"] is not None
            and outcome["recovery_24h"] == "normal"
            and outcome["recovery_48h"] == "normal"
            and outcome["pain"] is False
            and outcome["illness"] is False
        )
        if green:
            assessment["disposition"] = "used"
            assessment["reaction"] = "GREEN"
            reasons.append("eligible_training_session")
        else:
            assessment["disposition"] = "supporting"
            assessment["reaction"] = "YELLOW"
            if context_confounded:
                reasons.append("context_confounded")
            if context_unknown:
                reasons.append("missing_context")
            if outcome["expected_rpe_met"] is False:
                reasons.append("effort_higher_than_intended")
            if outcome["pacing"] == "mild_unplanned_fade":
                reasons.append("unplanned_fade")
            if outcome["rpe_scale"] is None or outcome["rpe"] is None:
                reasons.append("named_rpe_observation_missing")
            if item["pace_seconds_per_unit"] is None:
                reasons.append("work_segment_pace_missing")
            if "delayed" in {outcome["recovery_24h"], outcome["recovery_48h"]}:
                reasons.append("delayed_recovery")
            if outcome["pain"] is None or outcome["illness"] is None:
                reasons.append("health_observation_unknown")
            if not reasons:
                reasons.append("missing_observations")
        return assessment

    if evidence_type in DIRECT_TYPES:
        red = (
            outcome["pain"] is True
            or outcome["illness"] is True
            or outcome["completed"] is False
            or outcome["protocol_complete"] is False
            or outcome["pacing"] == "significant_fade"
            or outcome["form"] == "deteriorated"
        )
        if red:
            assessment["disposition"] = "supporting"
            assessment["reaction"] = "RED"
            reasons.append("benchmark_not_suitable_for_activation")
            return assessment
        green = (
            not context_unknown
            and not context_confounded
            and outcome["protocol_complete"] is True
            and outcome["pacing"] in {"stable", "planned_fade", "mild_unplanned_fade"}
            and outcome["form"] in {"stable", "unknown"}
            and outcome["pain"] is False
            and outcome["illness"] is False
        )
        if green:
            assessment["disposition"] = "used"
            assessment["reaction"] = "GREEN"
            reasons.append("eligible_direct_benchmark")
        else:
            assessment["disposition"] = "supporting"
            assessment["reaction"] = "YELLOW"
            if context_confounded:
                reasons.append("context_confounded")
            if context_unknown:
                reasons.append("missing_context")
            if outcome["pain"] is None or outcome["illness"] is None:
                reasons.append("health_observation_unknown")
            if not reasons:
                reasons.append("benchmark_incomplete_context")
        return assessment

    reasons.append("unsupported_evidence_type")
    return assessment


def direct_confidence(item: dict[str, Any]) -> tuple[str, str]:
    if item["type"] in {"race", "lab_test"}:
        return "VALIDATED", "high"
    if item["prior_comparable_count"] >= 1:
        return "VALIDATED", "high" if item["type"] == "standardized_time_trial" else "medium"
    return "VALIDATED", "medium"


def find_strongest_direct(
    data: dict[str, Any], assessments: list[dict[str, Any]], warnings: list[str]
) -> dict[str, Any] | None:
    by_id = {item["id"]: item for item in data["evidence"]}
    rank = {"lab_test": 4, "race": 4, "standardized_time_trial": 3, "field_test": 2}
    eligible: list[dict[str, Any]] = []
    current = data["current_anchor"]
    current_date = date.fromisoformat(current["measured_at"]) if current["measured_at"] else None
    continuity_broken = (
        data["readiness"]["material_training_interruption"]
        or data["readiness"]["material_change_since_anchor"]
    )
    continuity_changed_at = (
        date.fromisoformat(data["readiness"]["continuity_changed_at"])
        if data["readiness"]["continuity_changed_at"]
        else None
    )
    for assessment in assessments:
        item = by_id[assessment["id"]]
        if (
            item["type"] in DIRECT_TYPES
            and assessment["disposition"] == "used"
            and assessment["reaction"] == "GREEN"
        ):
            observed_at = date.fromisoformat(item["date"])
            if current_date is not None and observed_at < current_date:
                assessment["disposition"] = "supporting"
                assessment["reasons"].append("older_than_current_anchor")
                continue
            if continuity_broken and continuity_changed_at is not None and observed_at <= continuity_changed_at:
                assessment["disposition"] = "supporting"
                assessment["reasons"].append("predates_continuity_change")
                continue
            typical = item["personal_typical_error_seconds_per_unit"]
            if (
                typical is not None
                and current["status"] != "none"
                and current["anchor_type"] == item["anchor_type"]
                and abs(item["pace_seconds_per_unit"] - current["pace_seconds_per_unit"]) <= typical
            ):
                assessment["reasons"].append("within_personal_typical_error")
                warnings.append("benchmark_change_within_personal_typical_error")
            if (
                typical is None
                and current["status"] != "none"
                and current["anchor_type"] == item["anchor_type"]
                and not math.isclose(
                    item["pace_seconds_per_unit"],
                    current["pace_seconds_per_unit"],
                    abs_tol=1e-9,
                )
            ):
                warnings.append("personal_typical_error_unavailable_do_not_claim_confirmed_change")
            eligible.append(item)
    if not eligible:
        return None
    eligible.sort(
        key=lambda item: (
            date.fromisoformat(item["date"]),
            rank[item["type"]],
            item["prior_comparable_count"],
        ),
        reverse=True,
    )
    return eligible[0]


def capability_result(
    data: dict[str, Any], direct: dict[str, Any] | None, continuity_broken: bool
) -> dict[str, Any]:
    current = data["current_anchor"]
    status_map = {
        "validated": "VALIDATED",
        "provisional": "PROVISIONAL",
        "stale": "STALE",
        "none": "UNAVAILABLE",
    }
    confidence_map = {
        "validated": "medium",
        "provisional": "low",
        "stale": "stale",
        "none": "low",
    }
    result = {
        "anchor_type": current["anchor_type"],
        "pace_seconds_per_unit": current["pace_seconds_per_unit"],
        "status": status_map[current["status"]],
        "confidence": confidence_map[current["status"]],
        "source_evidence_ids": [],
        "measured_at": current["measured_at"],
        "source_type": current["source_type"],
        "protocol_id": current["protocol_id"],
        "surface": current["surface"],
        "record_action": "UNCHANGED",
    }
    if direct is not None:
        state, confidence = direct_confidence(direct)
        if state == "PROVISIONAL" and current["status"] == "validated":
            return result
        had_anchor = current["status"] != "none"
        changed = (
            current["anchor_type"] != direct["anchor_type"]
            or current["pace_seconds_per_unit"] is None
            or not math.isclose(current["pace_seconds_per_unit"], direct["pace_seconds_per_unit"], abs_tol=1e-9)
            or current["measured_at"] != direct["date"]
            or current["source_type"] != direct["type"]
            or current["protocol_id"] != direct["protocol_id"]
            or current["surface"] != direct["surface"]
        )
        result.update(
            {
                "anchor_type": direct["anchor_type"],
                "pace_seconds_per_unit": direct["pace_seconds_per_unit"],
                "status": state,
                "confidence": confidence,
                "source_evidence_ids": [direct["id"]],
                "measured_at": direct["date"],
                "source_type": direct["type"],
                "protocol_id": direct["protocol_id"],
                "surface": direct["surface"],
                "record_action": "SUPERSEDE" if had_anchor and changed else ("UNCHANGED" if had_anchor else "ACTIVATE"),
            }
        )
    elif continuity_broken:
        result["status"] = "STALE"
        result["confidence"] = "stale"
        result["record_action"] = "MARK_STALE"
    return result


def candidate_supported(
    data: dict[str, Any], assessments: list[dict[str, Any]]
) -> tuple[bool, str, int]:
    candidate = data["candidate_prescription"]
    if candidate is None:
        return False, "candidate_missing", 0
    by_id = {item["id"]: item for item in data["evidence"]}
    assessed = {item["id"]: item for item in assessments}
    source_ids = set(candidate["source_evidence_ids"])
    basis = candidate["basis"]

    def matching(evidence_type: str, dispositions: set[str]) -> list[str]:
        return [
            item_id
            for item_id in source_ids
            if item_id in by_id
            and by_id[item_id]["type"] == evidence_type
            and assessed[item_id]["disposition"] in dispositions
        ]

    if basis == "direct_benchmark":
        valid = [
            item_id
            for item_id in source_ids
            if item_id in by_id
            and by_id[item_id]["type"] in DIRECT_TYPES
            and assessed[item_id]["disposition"] == "used"
            and assessed[item_id]["reaction"] == "GREEN"
            and "within_personal_typical_error" not in assessed[item_id]["reasons"]
        ]
        return bool(valid), "direct_benchmark_missing_or_ineligible", 1
    if basis in {"training_trend", "coach_judgment"}:
        candidate_pace = candidate["pace_seconds_per_unit"]
        sessions = [
            (by_id[item["id"]], item)
            for item in assessments
            if by_id[item["id"]]["type"] == TRAINING_TYPE
            and by_id[item["id"]]["supports_domain"] == data["review_domain"]
            and item["disposition"] != "rejected"
        ]
        sessions.sort(key=lambda pair: date.fromisoformat(pair[0]["date"]), reverse=True)
        recent = sessions[:5]
        recent_green_ids = {
            item["id"]
            for evidence, item in recent
            if item["disposition"] == "used" and item["reaction"] == "GREEN"
            and evidence["pace_seconds_per_unit"] is not None
            and evidence["pace_seconds_per_unit"] <= candidate_pace + 1.0
        }
        supported_green_ids = recent_green_ids & source_ids
        return (
            len(recent_green_ids) >= 3 and len(supported_green_ids) >= 3,
            "training_trend_needs_three_green_of_latest_five",
            1,
        )
    if basis == "adjacent_estimate":
        return bool(matching("adjacent_distance_estimate", {"supporting"})), "adjacent_estimate_missing", 2
    if basis == "device_estimate":
        return bool(matching("device_estimate", {"supporting"})), "device_estimate_missing", 2
    return False, "unsupported_candidate_basis", 0


def build_prescription(
    data: dict[str, Any],
    decision: str,
    capability: dict[str, Any],
) -> dict[str, Any]:
    current = data["current_prescription"]
    candidate = data["candidate_prescription"]
    previous = current["pace_seconds_per_unit"] if current["status"] == "validated" else None
    candidate_pace = candidate["pace_seconds_per_unit"] if candidate is not None else None
    rollback = candidate["rollback_pace_seconds_per_unit"] if candidate is not None else previous
    source_anchor = capability["anchor_type"] if capability["anchor_type"] != "none" else current["source_anchor_type"]
    if source_anchor == "none" and candidate is not None:
        source_anchor = "same_domain_training"
    validated_at = current["validated_at"]

    if data["review_domain"] == "conversational":
        return {
            "previous_pace_seconds_per_unit": None,
            "candidate_pace_seconds_per_unit": None,
            "resulting_pace_seconds_per_unit": None,
            "rollback_pace_seconds_per_unit": None,
            "state": "VALIDATED",
            "record_action": "UNCHANGED",
            "source_anchor_type": "none",
            "validated_at": None,
        }
    if decision == "VALIDATED":
        return {
            "previous_pace_seconds_per_unit": previous,
            "candidate_pace_seconds_per_unit": candidate_pace,
            "resulting_pace_seconds_per_unit": candidate_pace,
            "rollback_pace_seconds_per_unit": rollback,
            "state": "VALIDATED",
            "record_action": "ACTIVATE" if previous is None else "SUPERSEDE",
            "source_anchor_type": source_anchor,
            "validated_at": data["review_date"],
        }
    if decision == "PROVISIONAL":
        return {
            "previous_pace_seconds_per_unit": previous,
            "candidate_pace_seconds_per_unit": candidate_pace,
            "resulting_pace_seconds_per_unit": previous,
            "rollback_pace_seconds_per_unit": rollback,
            "state": "PROVISIONAL",
            "record_action": "CREATE_PROVISIONAL",
            "source_anchor_type": current["source_anchor_type"],
            "validated_at": validated_at,
        }
    if decision == "ROLLED_BACK":
        restored = rollback if rollback is not None else previous
        return {
            "previous_pace_seconds_per_unit": previous,
            "candidate_pace_seconds_per_unit": candidate_pace,
            "resulting_pace_seconds_per_unit": restored,
            "rollback_pace_seconds_per_unit": rollback,
            "state": "VALIDATED" if restored is not None else "UNAVAILABLE",
            "record_action": "RESTORE" if restored is not None else "INVALIDATE",
            "source_anchor_type": current["source_anchor_type"],
            "validated_at": current["validated_at"] if restored is not None else None,
        }
    if decision == "STALE":
        return {
            "previous_pace_seconds_per_unit": previous,
            "candidate_pace_seconds_per_unit": candidate_pace,
            "resulting_pace_seconds_per_unit": None,
            "rollback_pace_seconds_per_unit": rollback,
            "state": "STALE",
            "record_action": "INVALIDATE",
            "source_anchor_type": current["source_anchor_type"],
            "validated_at": current["validated_at"],
        }
    state_map = {"validated": "VALIDATED", "provisional": "PROVISIONAL", "stale": "STALE", "none": "UNAVAILABLE"}
    resulting = current["pace_seconds_per_unit"] if current["status"] == "validated" else None
    return {
        "previous_pace_seconds_per_unit": previous,
        "candidate_pace_seconds_per_unit": candidate_pace,
        "resulting_pace_seconds_per_unit": resulting,
        "rollback_pace_seconds_per_unit": rollback,
        "state": state_map[current["status"]],
        "record_action": "UNCHANGED",
        "source_anchor_type": current["source_anchor_type"],
        "validated_at": current["validated_at"],
    }


def next_action_for(
    decision: str, data: dict[str, Any], required_green: int, safety_block: bool
) -> dict[str, Any]:
    candidate = data["candidate_prescription"]
    pace = candidate["pace_seconds_per_unit"] if candidate is not None and decision == "PROVISIONAL" else None
    action_map = {
        "HOLD": "keep_current_or_collect_evidence",
        "PROVISIONAL": "run_same_domain_validation",
        "VALIDATED": "use_validated_same_domain_prescription",
        "ROLLED_BACK": "restore_previous_validated_prescription",
        "STALE": "reassess_before_numeric_hard_training",
    }
    if data["review_domain"] == "conversational":
        action_map["HOLD"] = "use_conversational_pace"
    if safety_block:
        action_map[decision] = "pause_hard_calibration_and_seek_appropriate_evaluation"
    return {
        "action": action_map[decision],
        "validation_domain": data["review_domain"] if decision == "PROVISIONAL" else None,
        "candidate_pace_seconds_per_unit": pace,
        "required_green_sessions": required_green if decision == "PROVISIONAL" else 0,
        "success_criteria": [
            "complete_the_familiar_same_domain_session",
            "meet_named_rpe_and_effort_target",
            "stable_pacing_and_form",
            "no_pain_or_illness",
            "normal_24h_and_48h_observations",
            "hold_other_load_axes_constant",
        ] if decision == "PROVISIONAL" and not safety_block else [],
        "yellow_action": "remain_provisional_and_repeat_after_normal_recovery" if decision == "PROVISIONAL" and not safety_block else None,
        "rollback_conditions": [
            "session_not_completed",
            "significant_unplanned_fade",
            "form_deterioration",
            "pain_or_illness",
        ] if decision == "PROVISIONAL" and not safety_block else [],
    }


def build_handoff(
    data: dict[str, Any],
    prescription: dict[str, Any],
    capability: dict[str, Any],
    safety_block: bool,
    additional_block_reason: str | None,
) -> dict[str, Any]:
    active_validated_available = (
        prescription["resulting_pace_seconds_per_unit"] is not None
        and prescription["validated_at"] is not None
        and prescription["state"] in {"VALIDATED", "PROVISIONAL"}
    )
    ready = (
        not safety_block
        and additional_block_reason is None
        and data["review_domain"] != "conversational"
        and active_validated_available
        and capability["status"] != "STALE"
    )
    if not ready:
        reason = "no_active_validated_prescription" if prescription["state"] == "PROVISIONAL" else "no_usable_validated_numeric_prescription"
        if safety_block:
            reason = "safety_gate_active"
        elif additional_block_reason is not None:
            reason = additional_block_reason
        elif capability["status"] == "STALE":
            reason = "capability_anchor_stale"
        elif data["review_domain"] == "conversational":
            reason = "conversational_pace_is_not_numeric"
        return {"ready": False, "reason": reason, "patch": None}
    return {
        "ready": True,
        "reason": (
            "active_validated_prescription_while_candidate_provisional"
            if prescription["state"] == "PROVISIONAL"
            else "validated_same_domain_prescription"
        ),
        "patch": {
            "review_domain": data["review_domain"],
            "unit": data["unit"],
            "pace_seconds_per_unit": prescription["resulting_pace_seconds_per_unit"],
            "status": "validated",
            "source_anchor_type": prescription["source_anchor_type"],
            "validated_at": prescription["validated_at"],
            "surface": data["target_surface"],
        },
    }


def evaluate(data: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    assessments = [assess_evidence(item, data) for item in data["evidence"]]
    readiness = data["readiness"]
    safety_reasons = [key for key in SAFETY_FIELDS if readiness[key]]
    safety_block = bool(safety_reasons)
    evidence_safety_signal = any(
        item["supports_domain"] == data["review_domain"]
        and item["type"] in (DIRECT_TYPES | {TRAINING_TYPE})
        and (item["outcome"]["pain"] is True or item["outcome"]["illness"] is True)
        for item in data["evidence"]
    )
    continuity_broken = readiness["material_training_interruption"] or readiness["material_change_since_anchor"]
    direct = find_strongest_direct(data, assessments, warnings)
    direct_for_capability = (
        None
        if safety_block
        or evidence_safety_signal
        or (data["mode"] == "validate" and continuity_broken)
        else direct
    )
    capability = capability_result(
        data,
        direct_for_capability,
        continuity_broken and direct_for_capability is None,
    )
    decision = "HOLD"
    required_green = 0

    if safety_block:
        warnings.extend(f"safety_gate:{reason}" for reason in safety_reasons)
        decision = "STALE" if continuity_broken else "HOLD"
    elif data["review_domain"] == "conversational":
        warnings.append("use_conversational_pace_without_compulsory_numeric_target")
        if data["candidate_prescription"] is not None:
            warnings.append("numeric_conversational_candidate_ignored")
        decision = "HOLD"
    elif data["mode"] == "assess" and evidence_safety_signal:
        warnings.append("evidence_safety_signal_requires_readiness_review")
        decision = "STALE" if continuity_broken else "HOLD"
    elif data["mode"] == "validate" and continuity_broken:
        warnings.append("material_continuity_change_invalidates_provisional_trial")
        decision = "STALE"
    elif data["mode"] == "assess" and continuity_broken and direct is None:
        warnings.append("material_continuity_change_requires_reassessment")
        decision = "STALE"
    elif data["mode"] == "assess":
        candidate = data["candidate_prescription"]
        supported, reason, required_green = candidate_supported(data, assessments)
        if candidate is None:
            warnings.append("candidate_missing_no_fixed_offset_invented")
            decision = "HOLD"
        elif not supported:
            warnings.append(reason)
            decision = "HOLD"
        else:
            current_pace = data["current_prescription"]["pace_seconds_per_unit"]
            faster = current_pace is not None and candidate["pace_seconds_per_unit"] < current_pace
            concurrent_axes = set(data["load_context"]["changed_axes"]) - {"pace"}
            if faster and concurrent_axes:
                warnings.append("faster_candidate_blocked_by_concurrent_load_change")
                decision = "HOLD"
            else:
                reliable_slower_direct = (
                    candidate["basis"] == "direct_benchmark"
                    and current_pace is not None
                    and candidate["pace_seconds_per_unit"] > current_pace
                    and direct is not None
                    and direct["id"] in candidate["source_evidence_ids"]
                    and direct_confidence(direct)[0] == "VALIDATED"
                    and candidate["pace_seconds_per_unit"] >= direct["pace_seconds_per_unit"]
                )
                if reliable_slower_direct:
                    decision = "VALIDATED"
                    required_green = 0
                    warnings.append("conservative_down_adjustment_from_trustworthy_direct_benchmark")
                else:
                    decision = "PROVISIONAL"
    else:
        candidate = data["candidate_prescription"]
        required_green = 2 if candidate["basis"] in {"adjacent_estimate", "device_estimate"} else 1
        by_id = {item["id"]: item for item in data["evidence"]}
        trials = [
            assessment
            for assessment in assessments
            if by_id[assessment["id"]]["type"] == TRAINING_TYPE
            and by_id[assessment["id"]]["supports_domain"] == data["review_domain"]
        ]
        red_count = sum(1 for item in trials if item["reaction"] == "RED")
        green_count = sum(
            1 for item in trials if item["disposition"] == "used" and item["reaction"] == "GREEN"
        )
        axes = set(data["load_context"]["changed_axes"])
        if red_count:
            decision = "ROLLED_BACK"
            warnings.append("provisional_trial_red_reaction")
        elif evidence_safety_signal:
            decision = "PROVISIONAL"
            warnings.append("validation_paused_by_evidence_safety_signal")
        elif axes != {"pace"}:
            decision = "PROVISIONAL"
            warnings.append("validation_confounded_by_load_axes")
        elif green_count >= required_green:
            decision = "VALIDATED"
            required_green = 0
        else:
            decision = "PROVISIONAL"
            warnings.append("validation_evidence_incomplete_or_yellow")

    prescription = build_prescription(data, decision, capability)
    if decision == "STALE":
        capability["status"] = "STALE"
        capability["confidence"] = "stale"
        if capability["record_action"] == "UNCHANGED":
            capability["record_action"] = "MARK_STALE"

    counts = {key: 0 for key in ("GREEN", "YELLOW", "RED", "NOT_APPLICABLE")}
    for item in assessments:
        counts[item["reaction"]] += 1
    slower_capability_needs_prescription_review = bool(
        direct_for_capability is not None
        and data["current_anchor"]["status"] == "validated"
        and data["current_anchor"]["anchor_type"] == direct_for_capability["anchor_type"]
        and direct_confidence(direct_for_capability)[0] == "VALIDATED"
        and direct_for_capability["pace_seconds_per_unit"] > data["current_anchor"]["pace_seconds_per_unit"]
        and "within_personal_typical_error"
        not in next(
            assessment["reasons"]
            for assessment in assessments
            if assessment["id"] == direct_for_capability["id"]
        )
        and decision != "VALIDATED"
    )
    handoff_block_reason = None
    if evidence_safety_signal:
        warnings.append("evidence_safety_signal_requires_readiness_review")
        handoff_block_reason = "evidence_safety_signal_requires_readiness_review"
    if slower_capability_needs_prescription_review:
        warnings.append("slower_capability_requires_prescription_review")
        if handoff_block_reason is None:
            handoff_block_reason = "slower_capability_requires_prescription_review"

    result = {
        "schema_version": OUTPUT_VERSION,
        "mode": data["mode"],
        "review_date": data["review_date"],
        "decision": decision,
        "review_domain": data["review_domain"],
        "unit": data["unit"],
        "target_surface": data["target_surface"],
        "capability_anchor": capability,
        "training_prescription": prescription,
        "evidence_summary": {
            "reaction_counts": counts,
            "assessments": assessments,
        },
        "unaffected_domains": [domain for domain in DOMAINS if domain != data["review_domain"]],
        "next_action": next_action_for(
            decision,
            data,
            required_green,
            safety_block or evidence_safety_signal,
        ),
        "generator_handoff": build_handoff(
            data,
            prescription,
            capability,
            safety_block,
            handoff_block_reason,
        ),
        "warnings": sorted(set(warnings)),
    }
    return result


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Calibration input JSON outside the skill")
    parser.add_argument("--output", required=True, type=Path, help="Result JSON outside the skill")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if sys.version_info < (3, 11):
        print("ERROR: Python 3.11 or newer is required", file=sys.stderr)
        return 2
    if is_inside_plugin(args.input) or is_inside_plugin(args.output):
        print("ERROR: runtime input and output must be outside the plugin repository", file=sys.stderr)
        return 2
    if args.input.resolve() == args.output.resolve():
        print("ERROR: input and output paths must differ", file=sys.stderr)
        return 2
    try:
        data = validate_input(load_json(args.input))
        result = evaluate(data)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (CalibrationInputError, OSError, UnicodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": "PASS", "decision": result["decision"], "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
