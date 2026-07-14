#!/usr/bin/env python3
"""Atomically apply one calibration result to a workspace pace-state file."""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import math
import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT_DIR))

from calibrate import (  # noqa: E402
    ANCHOR_TYPES,
    DOMAINS,
    OUTPUT_VERSION,
    PRESCRIPTION_SOURCES,
    SOURCE_TYPES,
    SURFACES,
    TARGET_SURFACES,
    CalibrationInputError,
    finite_number,
    is_inside_plugin,
    load_json,
)


STATE_VERSION = "running-pace-state.v1"
TEMPLATE_PATH = SKILL_ROOT / "references" / "pace-state-template.json"
DECISIONS = {"HOLD", "PROVISIONAL", "VALIDATED", "ROLLED_BACK", "STALE"}
CAPABILITY_STATES = {"VALIDATED", "PROVISIONAL", "STALE", "UNAVAILABLE"}
PRESCRIPTION_STATES = {"VALIDATED", "PROVISIONAL", "STALE", "UNAVAILABLE"}
CONFIDENCE = {"high", "medium", "low", "stale"}
SURFACE_ORDER = {"outdoor": 0, "track": 1, "treadmill": 2}
DOMAIN_ORDER = {domain: index for index, domain in enumerate(DOMAINS)}
METRES_PER_MILE = 1609.344


class PaceStateError(ValueError):
    """Raised when a pace-state transition is malformed or unsafe."""


def _object(value: Any, path: str, keys: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise PaceStateError(f"{path} must be an object")
    actual = set(value)
    missing = sorted(keys - actual)
    extra = sorted(actual - keys)
    if missing:
        raise PaceStateError(f"{path} missing fields: {', '.join(missing)}")
    if extra:
        raise PaceStateError(f"{path} has unknown fields: {', '.join(extra)}")
    return value


def _enum(value: Any, allowed: set[str] | tuple[str, ...], path: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise PaceStateError(f"{path} must be one of: {', '.join(sorted(allowed))}")
    return value


def _pace(value: Any, path: str, *, nullable: bool = False) -> float | None:
    if value is None and nullable:
        return None
    if not finite_number(value) or float(value) <= 0:
        raise PaceStateError(f"{path} must be a positive finite number" + (" or null" if nullable else ""))
    return float(value)


def _date(value: Any, path: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str):
        raise PaceStateError(f"{path} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise PaceStateError(f"{path} must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise PaceStateError(f"{path} must use YYYY-MM-DD")
    return value


def _string(value: Any, path: str, *, nullable: bool = False) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise PaceStateError(f"{path} must be a non-empty string of at most 120 characters")
    return value


def _validate_capability(raw: Any, path: str) -> dict[str, Any]:
    keys = {
        "anchor_type",
        "pace_seconds_per_unit",
        "status",
        "confidence",
        "source_evidence_ids",
        "measured_at",
        "source_type",
        "protocol_id",
        "surface",
    }
    item = _object(raw, path, keys)
    anchor_type = _enum(item["anchor_type"], ANCHOR_TYPES, f"{path}.anchor_type")
    pace = _pace(item["pace_seconds_per_unit"], f"{path}.pace_seconds_per_unit", nullable=True)
    status = _enum(item["status"], CAPABILITY_STATES, f"{path}.status")
    _enum(item["confidence"], CONFIDENCE, f"{path}.confidence")
    ids = item["source_evidence_ids"]
    if not isinstance(ids, list):
        raise PaceStateError(f"{path}.source_evidence_ids must be an array")
    for index, evidence_id in enumerate(ids):
        _string(evidence_id, f"{path}.source_evidence_ids[{index}]")
    if len(set(ids)) != len(ids):
        raise PaceStateError(f"{path}.source_evidence_ids must be unique")
    measured_at = _date(item["measured_at"], f"{path}.measured_at", nullable=True)
    source_type = _enum(item["source_type"], SOURCE_TYPES, f"{path}.source_type")
    _string(item["protocol_id"], f"{path}.protocol_id", nullable=True)
    _enum(item["surface"], SURFACES, f"{path}.surface")
    empty = anchor_type == "none" and pace is None and measured_at is None and source_type == "none"
    if status == "UNAVAILABLE" and not empty:
        raise PaceStateError(f"{path} with UNAVAILABLE status must be empty")
    if status != "UNAVAILABLE" and (anchor_type == "none" or pace is None or measured_at is None or source_type == "none"):
        raise PaceStateError(f"{path} with an active status requires a complete anchor")
    return item


def _validate_validated(raw: Any, path: str, *, nullable: bool = True) -> dict[str, Any] | None:
    if raw is None and nullable:
        return None
    item = _object(raw, path, {"pace_seconds_per_unit", "source_anchor_type", "validated_at"})
    _pace(item["pace_seconds_per_unit"], f"{path}.pace_seconds_per_unit")
    source = _enum(item["source_anchor_type"], PRESCRIPTION_SOURCES, f"{path}.source_anchor_type")
    if source == "none":
        raise PaceStateError(f"{path}.source_anchor_type cannot be none")
    _date(item["validated_at"], f"{path}.validated_at")
    return item


def _validate_provisional(raw: Any, path: str) -> dict[str, Any] | None:
    if raw is None:
        return None
    item = _object(
        raw,
        path,
        {"pace_seconds_per_unit", "source_anchor_type", "proposed_on", "required_green_sessions"},
    )
    _pace(item["pace_seconds_per_unit"], f"{path}.pace_seconds_per_unit")
    source = _enum(item["source_anchor_type"], PRESCRIPTION_SOURCES, f"{path}.source_anchor_type")
    if source == "none":
        raise PaceStateError(f"{path}.source_anchor_type cannot be none")
    _date(item["proposed_on"], f"{path}.proposed_on")
    required = item["required_green_sessions"]
    if type(required) is not int or required < 1:
        raise PaceStateError(f"{path}.required_green_sessions must be a positive integer")
    return item


def validate_state(raw: Any) -> dict[str, Any]:
    state = _object(raw, "state", {"schema_version", "revision", "updated_on", "records"})
    if state["schema_version"] != STATE_VERSION:
        raise PaceStateError(f"state.schema_version must be {STATE_VERSION}")
    revision = state["revision"]
    if type(revision) is not int or revision < 0:
        raise PaceStateError("state.revision must be a non-negative integer")
    updated_on = _date(state["updated_on"], "state.updated_on", nullable=True)
    records = state["records"]
    if not isinstance(records, list):
        raise PaceStateError("state.records must be an array")
    keys_seen: set[tuple[str, str]] = set()
    for index, raw_record in enumerate(records):
        path = f"state.records[{index}]"
        record = _object(
            raw_record,
            path,
            {
                "domain",
                "surface",
                "unit",
                "capability",
                "active_validated",
                "provisional",
                "rollback",
                "normal_plan_handoff",
                "last_decision",
                "reviewed_on",
            },
        )
        domain = _enum(record["domain"], DOMAINS, f"{path}.domain")
        surface = _enum(record["surface"], TARGET_SURFACES, f"{path}.surface")
        _enum(record["unit"], {"km", "mile"}, f"{path}.unit")
        _validate_capability(record["capability"], f"{path}.capability")
        active = _validate_validated(record["active_validated"], f"{path}.active_validated")
        _validate_provisional(record["provisional"], f"{path}.provisional")
        _validate_validated(record["rollback"], f"{path}.rollback")
        handoff = _object(record["normal_plan_handoff"], f"{path}.normal_plan_handoff", {"ready", "reason"})
        if type(handoff["ready"]) is not bool:
            raise PaceStateError(f"{path}.normal_plan_handoff.ready must be boolean")
        _string(handoff["reason"], f"{path}.normal_plan_handoff.reason")
        if handoff["ready"] and active is None:
            raise PaceStateError(f"{path} cannot be handoff-ready without active_validated")
        _enum(record["last_decision"], DECISIONS, f"{path}.last_decision")
        reviewed_on = _date(record["reviewed_on"], f"{path}.reviewed_on")
        if updated_on is not None and reviewed_on > updated_on:
            raise PaceStateError(f"{path}.reviewed_on cannot be after state.updated_on")
        if domain == "conversational" and (
            active is not None or record["provisional"] is not None or handoff["ready"]
        ):
            raise PaceStateError(f"{path} cannot store a numeric conversational prescription")
        key = (domain, surface)
        if key in keys_seen:
            raise PaceStateError(f"duplicate pace-state key: {domain}/{surface}")
        keys_seen.add(key)
    if revision == 0 and (updated_on is not None or records):
        raise PaceStateError("revision-zero state must be the empty template")
    if revision > 0 and updated_on is None:
        raise PaceStateError("non-empty revision requires state.updated_on")
    return state


def _validate_result(raw: Any) -> dict[str, Any]:
    keys = {
        "schema_version",
        "mode",
        "review_date",
        "decision",
        "review_domain",
        "unit",
        "target_surface",
        "capability_anchor",
        "training_prescription",
        "evidence_summary",
        "unaffected_domains",
        "next_action",
        "generator_handoff",
        "warnings",
    }
    result = _object(raw, "result", keys)
    if result["schema_version"] != OUTPUT_VERSION:
        raise PaceStateError(f"result.schema_version must be {OUTPUT_VERSION}")
    _enum(result["mode"], {"assess", "validate"}, "result.mode")
    _date(result["review_date"], "result.review_date")
    decision = _enum(result["decision"], DECISIONS, "result.decision")
    domain = _enum(result["review_domain"], DOMAINS, "result.review_domain")
    unit = _enum(result["unit"], {"km", "mile"}, "result.unit")
    surface = _enum(result["target_surface"], TARGET_SURFACES, "result.target_surface")

    capability_raw = _object(
        result["capability_anchor"],
        "result.capability_anchor",
        {
            "anchor_type",
            "pace_seconds_per_unit",
            "status",
            "confidence",
            "source_evidence_ids",
            "measured_at",
            "source_type",
            "protocol_id",
            "surface",
            "record_action",
        },
    )
    capability = {key: value for key, value in capability_raw.items() if key != "record_action"}
    _validate_capability(capability, "result.capability_anchor")
    _enum(capability_raw["record_action"], {"UNCHANGED", "ACTIVATE", "SUPERSEDE", "MARK_STALE"}, "result.capability_anchor.record_action")

    prescription = _object(
        result["training_prescription"],
        "result.training_prescription",
        {
            "previous_pace_seconds_per_unit",
            "candidate_pace_seconds_per_unit",
            "resulting_pace_seconds_per_unit",
            "rollback_pace_seconds_per_unit",
            "state",
            "record_action",
            "source_anchor_type",
            "validated_at",
        },
    )
    for field in (
        "previous_pace_seconds_per_unit",
        "candidate_pace_seconds_per_unit",
        "resulting_pace_seconds_per_unit",
        "rollback_pace_seconds_per_unit",
    ):
        _pace(prescription[field], f"result.training_prescription.{field}", nullable=True)
    state = _enum(prescription["state"], PRESCRIPTION_STATES, "result.training_prescription.state")
    _enum(
        prescription["record_action"],
        {"UNCHANGED", "CREATE_PROVISIONAL", "ACTIVATE", "SUPERSEDE", "RESTORE", "INVALIDATE"},
        "result.training_prescription.record_action",
    )
    _enum(prescription["source_anchor_type"], PRESCRIPTION_SOURCES, "result.training_prescription.source_anchor_type")
    _date(prescription["validated_at"], "result.training_prescription.validated_at", nullable=True)

    next_action = result["next_action"]
    if not isinstance(next_action, dict):
        raise PaceStateError("result.next_action must be an object")
    required_green = next_action.get("required_green_sessions")
    if type(required_green) is not int or required_green < 0:
        raise PaceStateError("result.next_action.required_green_sessions must be a non-negative integer")

    handoff = _object(result["generator_handoff"], "result.generator_handoff", {"ready", "reason", "patch"})
    if type(handoff["ready"]) is not bool:
        raise PaceStateError("result.generator_handoff.ready must be boolean")
    _string(handoff["reason"], "result.generator_handoff.reason")
    patch = handoff["patch"]
    if handoff["ready"]:
        patch = _object(
            patch,
            "result.generator_handoff.patch",
            {"review_domain", "unit", "pace_seconds_per_unit", "status", "source_anchor_type", "validated_at", "surface"},
        )
        if patch["review_domain"] != domain or patch["unit"] != unit or patch["surface"] != surface:
            raise PaceStateError("result.generator_handoff.patch key fields must match the result")
        _pace(patch["pace_seconds_per_unit"], "result.generator_handoff.patch.pace_seconds_per_unit")
        if patch["status"] != "validated":
            raise PaceStateError("result.generator_handoff.patch.status must be validated")
        _enum(patch["source_anchor_type"], PRESCRIPTION_SOURCES - {"none"}, "result.generator_handoff.patch.source_anchor_type")
        _date(patch["validated_at"], "result.generator_handoff.patch.validated_at")
        if prescription["resulting_pace_seconds_per_unit"] is None or not math.isclose(
            patch["pace_seconds_per_unit"], prescription["resulting_pace_seconds_per_unit"], abs_tol=1e-6
        ):
            raise PaceStateError("handoff pace must match the resulting prescription")
    elif patch is not None:
        raise PaceStateError("non-ready generator handoff cannot contain a patch")

    if decision == "PROVISIONAL":
        if state != "PROVISIONAL" or prescription["candidate_pace_seconds_per_unit"] is None or required_green < 1:
            raise PaceStateError("PROVISIONAL result requires a candidate and validation count")
    if decision == "STALE" and (state != "STALE" or handoff["ready"]):
        raise PaceStateError("STALE result must invalidate normal-plan handoff")
    if domain == "conversational" and (handoff["ready"] or patch is not None):
        raise PaceStateError("conversational result cannot contain a numeric handoff")
    return result


def _validated_from_patch(patch: dict[str, Any]) -> dict[str, Any]:
    return {
        "pace_seconds_per_unit": patch["pace_seconds_per_unit"],
        "source_anchor_type": patch["source_anchor_type"],
        "validated_at": patch["validated_at"],
    }


def _convert_pace(value: float, old_unit: str, new_unit: str) -> float:
    if old_unit == new_unit:
        return value
    if old_unit == "km" and new_unit == "mile":
        return value * METRES_PER_MILE / 1000.0
    return value * 1000.0 / METRES_PER_MILE


def _convert_record_unit(record: dict[str, Any], unit: str) -> dict[str, Any]:
    converted = copy.deepcopy(record)
    old_unit = converted["unit"]
    if old_unit == unit:
        return converted
    capability = converted["capability"]
    if capability["pace_seconds_per_unit"] is not None:
        capability["pace_seconds_per_unit"] = _convert_pace(capability["pace_seconds_per_unit"], old_unit, unit)
    for field in ("active_validated", "provisional", "rollback"):
        prescription = converted[field]
        if prescription is not None:
            prescription["pace_seconds_per_unit"] = _convert_pace(
                prescription["pace_seconds_per_unit"], old_unit, unit
            )
    converted["unit"] = unit
    return converted


def transition_state(state: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    current = copy.deepcopy(validate_state(copy.deepcopy(state)))
    calibration = _validate_result(copy.deepcopy(result))
    domain = calibration["review_domain"]
    surface = calibration["target_surface"]
    unit = calibration["unit"]
    reviewed_on = calibration["review_date"]
    decision = calibration["decision"]
    prescription = calibration["training_prescription"]
    handoff = calibration["generator_handoff"]

    index = next(
        (
            record_index
            for record_index, record in enumerate(current["records"])
            if record["domain"] == domain and record["surface"] == surface
        ),
        None,
    )
    existing = _convert_record_unit(current["records"][index], unit) if index is not None else None
    if existing is None and calibration["mode"] == "validate":
        raise PaceStateError("validate result requires an existing provisional state record")
    if existing is not None and reviewed_on < existing["reviewed_on"]:
        raise PaceStateError("calibration result is older than the current domain/surface record")
    if existing is not None:
        existing_pace = (
            existing["active_validated"]["pace_seconds_per_unit"]
            if existing["active_validated"] is not None
            else None
        )
        result_previous = prescription["previous_pace_seconds_per_unit"]
        previous_matches = (
            existing_pace is None
            and result_previous is None
            or existing_pace is not None
            and result_previous is not None
            and math.isclose(existing_pace, result_previous, abs_tol=1e-6)
        )
        if not previous_matches:
            raise PaceStateError("calibration result was not based on the current active validated prescription")
        if calibration["mode"] == "validate":
            existing_candidate = existing["provisional"]
            result_candidate = prescription["candidate_pace_seconds_per_unit"]
            if (
                existing_candidate is None
                or result_candidate is None
                or not math.isclose(
                    existing_candidate["pace_seconds_per_unit"], result_candidate, abs_tol=1e-6
                )
            ):
                raise PaceStateError("validate result does not match the current provisional candidate")

    active = copy.deepcopy(existing["active_validated"]) if existing is not None else None
    provisional = copy.deepcopy(existing["provisional"]) if existing is not None else None
    rollback = copy.deepcopy(existing["rollback"]) if existing is not None else None
    if handoff["ready"]:
        active_from_result = _validated_from_patch(handoff["patch"])
    else:
        active_from_result = None

    if decision == "PROVISIONAL":
        if active_from_result is not None:
            active = active_from_result
        candidate_pace = prescription["candidate_pace_seconds_per_unit"]
        source_anchor = calibration["capability_anchor"]["anchor_type"]
        if source_anchor == "none":
            source_anchor = "same_domain_training"
        same_candidate = (
            provisional is not None
            and math.isclose(provisional["pace_seconds_per_unit"], candidate_pace, abs_tol=1e-6)
        )
        proposed_on = provisional["proposed_on"] if same_candidate else reviewed_on
        provisional = {
            "pace_seconds_per_unit": candidate_pace,
            "source_anchor_type": source_anchor,
            "proposed_on": proposed_on,
            "required_green_sessions": calibration["next_action"]["required_green_sessions"],
        }
        if active is not None:
            rollback = copy.deepcopy(active)
    elif decision == "VALIDATED":
        if active_from_result is None:
            raise PaceStateError("VALIDATED result requires a ready validated handoff")
        if active is not None and not math.isclose(
            active["pace_seconds_per_unit"], active_from_result["pace_seconds_per_unit"], abs_tol=1e-6
        ):
            rollback = copy.deepcopy(active)
        elif rollback is None and provisional is not None and prescription["rollback_pace_seconds_per_unit"] is not None:
            rollback = {
                "pace_seconds_per_unit": prescription["rollback_pace_seconds_per_unit"],
                "source_anchor_type": active_from_result["source_anchor_type"],
                "validated_at": active_from_result["validated_at"],
            }
        active = active_from_result
        provisional = None
    elif decision == "ROLLED_BACK":
        active = active_from_result
        rollback = copy.deepcopy(active_from_result) if active_from_result is not None else rollback
        provisional = None
    elif decision == "STALE":
        if active is not None:
            rollback = copy.deepcopy(active)
        active = None
        provisional = None
    elif handoff["ready"]:
        active = active_from_result

    capability_raw = calibration["capability_anchor"]
    capability = {
        key: copy.deepcopy(value)
        for key, value in capability_raw.items()
        if key != "record_action"
    }
    record = {
        "domain": domain,
        "surface": surface,
        "unit": unit,
        "capability": capability,
        "active_validated": active,
        "provisional": provisional,
        "rollback": rollback,
        "normal_plan_handoff": {
            "ready": handoff["ready"],
            "reason": handoff["reason"],
        },
        "last_decision": decision,
        "reviewed_on": reviewed_on,
    }
    if index is None:
        current["records"].append(record)
    else:
        current["records"][index] = record
    current["records"].sort(key=lambda item: (DOMAIN_ORDER[item["domain"]], SURFACE_ORDER[item["surface"]]))
    current["revision"] += 1
    current["updated_on"] = max(filter(None, (current["updated_on"], reviewed_on)))
    return validate_state(current)


def _load_initial_state(state_path: Path) -> dict[str, Any]:
    if state_path.exists():
        if not state_path.is_file():
            raise PaceStateError("state path must be a file")
        return validate_state(load_json(state_path))
    return validate_state(load_json(TEMPLATE_PATH))


def _atomic_write(path: Path, state: dict[str, Any]) -> None:
    serialized = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        directory_descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def apply_result(state_path: Path, result_path: Path, expected_revision: int) -> dict[str, Any]:
    if is_inside_plugin(state_path) or is_inside_plugin(result_path):
        raise PaceStateError("runtime state and result must be outside the plugin repository")
    if state_path.resolve() == result_path.resolve():
        raise PaceStateError("state and result paths must differ")
    if expected_revision < 0:
        raise PaceStateError("expected revision must be non-negative")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = state_path.with_name(f".{state_path.name}.lock")
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        state = _load_initial_state(state_path)
        if state["revision"] != expected_revision:
            raise PaceStateError(
                f"revision mismatch: expected {expected_revision}, found {state['revision']}"
            )
        result = _validate_result(load_json(result_path))
        updated = transition_state(state, result)
        _atomic_write(state_path, updated)
        return updated


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", required=True, type=Path, help="Workspace pace-state JSON outside the plugin")
    parser.add_argument("--result", required=True, type=Path, help="Calibration result JSON outside the plugin")
    parser.add_argument("--expected-revision", required=True, type=int, help="Current workspace state revision")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 11):
        print("ERROR: Python 3.11 or newer is required", file=sys.stderr)
        return 2
    args = parse_args(argv or sys.argv[1:])
    try:
        updated = apply_result(args.state, args.result, args.expected_revision)
    except (CalibrationInputError, PaceStateError, OSError, UnicodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "status": "PASS",
                "revision": updated["revision"],
                "state": str(args.state),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
