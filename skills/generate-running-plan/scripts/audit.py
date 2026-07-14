#!/usr/bin/env python3
"""Audit the static skill bundle or a generated 12-week planning skeleton."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any


SKILL_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = SKILL_ROOT.parents[1]
CATALOG_PATH = SKILL_ROOT / "references" / "workout-catalog.json"
PACE_RULES_PATH = SKILL_ROOT / "references" / "pace-rules.md"

KM_PER_MILE = 1.609344
EFFORT_MULTIPLIER = {"easy": 1.00, "medium": 1.10, "hard": 1.20}
NON_LOW_CAP = {"easy": 0.15, "medium": 0.20, "hard": 0.25}
VALID_PHASES = {"build", "deload", "race_specific", "taper", "assessment"}
TEXT_SUFFIXES = {".json", ".md", ".py", ".txt", ".yaml", ".yml", ".toml"}
WEEKDAYS = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
}
PACE_KEYS = ("pace_3k", "pace_5k", "pace_10k", "pace_lt", "pace_hm")
PACE_PATTERN = re.compile(r"^[0-9]{1,2}:[0-5][0-9]/(km|mile)$")
PACE_SOURCE_METHODS = {
    "pace_3k": {"race", "standardized_tt", "repeated_training", "device", None},
    "pace_5k": {"race", "standardized_tt", "repeated_training", "device", None},
    "pace_10k": {"race", "standardized_tt", "repeated_training", "estimate", None},
    "pace_lt": {"lab", "standardized_30min_tt", "repeated_training", "device", None},
    "pace_hm": {"race", "repeated_race_pace_blocks", "estimate", None},
}


class AuditInputError(ValueError):
    """Raised when an audit input cannot be interpreted safely."""


@dataclass
class AuditReport:
    scope: str
    checks: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def require(self, condition: bool, message: str) -> bool:
        self.checks += 1
        if not condition:
            self.errors.append(message)
        return condition

    def warn(self, condition: bool, message: str) -> bool:
        self.checks += 1
        if not condition:
            self.warnings.append(message)
        return condition

    @property
    def passed(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "status": "PASS" if self.passed else "FAIL",
            "checks": self.checks,
            "errors": self.errors,
            "warnings": self.warnings,
        }


@dataclass(frozen=True)
class DistanceMetrics:
    total_m: int = 0
    structured_m: int = 0
    quality_m: int = 0

    def __add__(self, other: "DistanceMetrics") -> "DistanceMetrics":
        return DistanceMetrics(
            self.total_m + other.total_m,
            self.structured_m + other.structured_m,
            self.quality_m + other.quality_m,
        )

    def __mul__(self, count: int) -> "DistanceMetrics":
        return DistanceMetrics(
            self.total_m * count,
            self.structured_m * count,
            self.quality_m * count,
        )


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AuditInputError(f"File not found: {path}") from exc
    except (OSError, UnicodeError) as exc:
        raise AuditInputError(f"Cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise AuditInputError(f"Invalid JSON in {path}: {exc}") from exc


def is_inside_plugin_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(PLUGIN_ROOT.resolve())
        return True
    except ValueError:
        return False


def finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def as_number(value: Any, label: str) -> float:
    if not finite_number(value):
        raise AuditInputError(f"{label} must be a finite number")
    return float(value)


def iso_date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise AuditInputError(f"{label} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise AuditInputError(f"{label} must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise AuditInputError(f"{label} must use YYYY-MM-DD")
    return parsed


def to_km(value: float, unit: str) -> float:
    return value * (KM_PER_MILE if unit == "mile" else 1.0)


def from_km(value: float, unit: str) -> float:
    return value / (KM_PER_MILE if unit == "mile" else 1.0)


def rounding_tolerance(unit: str, terms: int = 1) -> float:
    """Allow for independent one-decimal rounding at the output boundary."""
    del unit
    return 0.055 * max(1, terms) + 0.015


def documented_pace_codes() -> set[str]:
    try:
        text = PACE_RULES_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise AuditInputError(f"Cannot read pace rules: {exc}") from exc
    return set(re.findall(r"^\|\s*([A-Z][A-Z0-9_]*)\s*\|", text, flags=re.MULTILINE))


def validate_embedded(
    embedded: Any,
    path: str,
    pace_codes: set[str],
    report: AuditReport,
) -> None:
    if not report.require(isinstance(embedded, list), f"{path}: embedded must be a list"):
        return
    for index, node in enumerate(embedded):
        node_path = f"{path}[{index}]"
        if not report.require(isinstance(node, dict), f"{node_path}: embedded node must be an object"):
            continue
        report.require(node.get("type") == "stride", f"{node_path}: unsupported embedded type")
        count = node.get("count")
        duration = node.get("duration_s")
        report.require(isinstance(count, int) and not isinstance(count, bool) and count > 0, f"{node_path}: stride count must be a positive integer")
        report.require(isinstance(duration, int) and not isinstance(duration, bool) and duration > 0, f"{node_path}: stride duration_s must be a positive integer")
        report.require(node.get("pace_code") in pace_codes, f"{node_path}: unknown pace_code {node.get('pace_code')!r}")
        report.require(
            node.get("distance_accounting") == "included_in_parent",
            f"{node_path}: embedded stride distance must be included_in_parent",
        )


def metrics_for_node(
    node: Any,
    path: str,
    pace_codes: set[str],
    report: AuditReport,
) -> DistanceMetrics:
    if not report.require(isinstance(node, dict), f"{path}: AST node must be an object"):
        return DistanceMetrics()
    node_type = node.get("type")

    if node_type == "run":
        distance = node.get("distance_m")
        if not report.require(
            isinstance(distance, int) and not isinstance(distance, bool) and distance > 0,
            f"{path}: run distance_m must be a positive integer",
        ):
            distance = 0
        distance_class = node.get("distance_class")
        report.require(
            distance_class in {"low", "structured_non_quality", "quality"},
            f"{path}: invalid distance_class {distance_class!r}",
        )
        report.require(node.get("pace_code") in pace_codes, f"{path}: unknown pace_code {node.get('pace_code')!r}")
        if "embedded" in node:
            validate_embedded(node["embedded"], f"{path}.embedded", pace_codes, report)
        structured = distance if distance_class in {"structured_non_quality", "quality"} else 0
        quality = distance if distance_class == "quality" else 0
        return DistanceMetrics(distance, structured, quality)

    if node_type == "recovery":
        counts = node.get("counts_toward_distance")
        report.require(isinstance(counts, bool), f"{path}: counts_toward_distance must be boolean")
        if "duration_s" in node:
            duration = node.get("duration_s")
            report.require(
                isinstance(duration, int) and not isinstance(duration, bool) and duration > 0,
                f"{path}: recovery duration_s must be a positive integer",
            )
        if not counts:
            return DistanceMetrics()
        distance = node.get("distance_m")
        if not report.require(
            isinstance(distance, int) and not isinstance(distance, bool) and distance > 0,
            f"{path}: counted recovery requires positive integer distance_m",
        ):
            return DistanceMetrics()
        distance_class = node.get("distance_class", "low")
        report.require(
            distance_class in {"low", "structured_non_quality", "quality"},
            f"{path}: invalid recovery distance_class {distance_class!r}",
        )
        if "pace_code" in node:
            report.require(node.get("pace_code") in pace_codes, f"{path}: unknown pace_code {node.get('pace_code')!r}")
        structured = distance if distance_class in {"structured_non_quality", "quality"} else 0
        quality = distance if distance_class == "quality" else 0
        return DistanceMetrics(distance, structured, quality)

    if node_type == "sequence":
        body = node.get("body")
        if not report.require(isinstance(body, list) and bool(body), f"{path}: sequence body must be a non-empty list"):
            return DistanceMetrics()
        result = DistanceMetrics()
        for index, child in enumerate(body):
            result += metrics_for_node(child, f"{path}.body[{index}]", pace_codes, report)
        return result

    if node_type == "repeat":
        count = node.get("count")
        body = node.get("body")
        valid_count = report.require(
            isinstance(count, int) and not isinstance(count, bool) and count > 0,
            f"{path}: repeat count must be a positive integer",
        )
        valid_body = report.require(isinstance(body, list) and bool(body), f"{path}: repeat body must be a non-empty list")
        if not valid_count or not valid_body:
            return DistanceMetrics()
        result = DistanceMetrics()
        for index, child in enumerate(body):
            result += metrics_for_node(child, f"{path}.body[{index}]", pace_codes, report)
        result *= count
        if "between_repeats" in node and count > 1:
            between = metrics_for_node(node["between_repeats"], f"{path}.between_repeats", pace_codes, report)
            result += between * (count - 1)
        if "after_block" in node:
            result += metrics_for_node(node["after_block"], f"{path}.after_block", pace_codes, report)
        return result

    report.require(False, f"{path}: unsupported AST node type {node_type!r}")
    return DistanceMetrics()


def metrics_for_steps(
    steps: Any,
    path: str,
    pace_codes: set[str],
    report: AuditReport,
) -> DistanceMetrics:
    if not report.require(isinstance(steps, list) and bool(steps), f"{path}: steps must be a non-empty list"):
        return DistanceMetrics()
    result = DistanceMetrics()
    for index, node in enumerate(steps):
        result += metrics_for_node(node, f"{path}[{index}]", pace_codes, report)
    return result


def privacy_patterns() -> list[tuple[str, re.Pattern[str]]]:
    copied = "cop" + "ied"
    exported = "export" + "ed"
    service = "run" + "na"
    screenshot = "screen" + "shot"
    file_scheme = "file" + "://"
    return [
        ("absolute home path", re.compile(r"/(?:Users|home)/[^/\s]+/")),
        ("Windows user path", re.compile(r"\b[A-Za-z]:\\(?:Users|Documents and Settings)\\", re.IGNORECASE)),
        ("file URI", re.compile(re.escape(file_scheme), re.IGNORECASE)),
        ("legacy source identifier", re.compile(r"\bCP[-_]?W\d{1,3}\b", re.IGNORECASE)),
        ("literal calendar date", re.compile(r"(?<![\d/])(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?!\d)")),
        ("literal absolute pace", re.compile(r"(?<![\d:])\d{1,2}:[0-5]\d\s*/\s*(?:km|mi(?:le)?)(?![A-Za-z])", re.IGNORECASE)),
        ("calendar export artifact", re.compile(r"\b[^\s/\\]+\.ics\b", re.IGNORECASE)),
        ("image capture artifact", re.compile(rf"\b(?:IMG[_-]?\d+|{screenshot}[_-]?\d*)\.(?:png|jpe?g|heic)\b", re.IGNORECASE)),
        (
            "copied-source provenance",
            re.compile(rf"\b(?:{copied}|{exported})\s+from\s+(?:{service}|an?\s+(?:account|athlete|profile))\b", re.IGNORECASE),
        ),
    ]


def scan_privacy(report: AuditReport) -> None:
    patterns = privacy_patterns()
    for path in sorted(SKILL_ROOT.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        relative = path.relative_to(SKILL_ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            report.require(False, f"privacy scan could not read {relative}: {exc}")
            continue
        for label, pattern in patterns:
            match = pattern.search(text)
            report.require(match is None, f"privacy scan: {relative} contains {label}")

        if path.suffix.lower() == ".json":
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                runtime_profile = {"stable_weekly_distance", "recent_training", "session_caps"}.issubset(payload)
                runtime_plan = str(payload.get("schema_version", "")).startswith("running-plan-")
                report.require(not runtime_profile, f"privacy scan: {relative} appears to contain runtime athlete input")
                report.require(not runtime_plan, f"privacy scan: {relative} appears to contain a generated athlete plan")


def audit_bundle() -> AuditReport:
    report = AuditReport("bundle")
    catalog = load_json(CATALOG_PATH)
    if not report.require(isinstance(catalog, dict), "catalog root must be an object"):
        return report

    report.require(catalog.get("schema_version") == "running-workout-library.v2", "unexpected catalog schema_version")
    report.require(catalog.get("privacy_class") == "anonymous_static_reference", "catalog privacy_class must be anonymous_static_reference")
    templates = catalog.get("templates")
    aliases = catalog.get("aliases")
    if not report.require(isinstance(templates, list), "catalog templates must be a list"):
        templates = []
    if not report.require(isinstance(aliases, list), "catalog aliases must be a list"):
        aliases = []
    report.require(catalog.get("template_count") == len(templates), "catalog template_count does not match templates")
    report.require(catalog.get("alias_count") == len(aliases), "catalog alias_count does not match aliases")

    registry = catalog.get("pace_codes")
    if not report.require(isinstance(registry, list) and bool(registry), "catalog pace_codes must be a non-empty list"):
        registry = []
    report.require(len(registry) == len(set(registry)), "catalog pace_codes contains duplicates")
    report.require(all(isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", code) for code in registry), "catalog pace_codes contains an invalid code")
    documented = documented_pace_codes()
    report.require(set(registry) == documented, "catalog pace_codes registry and pace-rules.md table differ")
    pace_codes = set(registry)

    template_ids: list[str] = []
    template_by_id: dict[str, dict] = {}
    for index, template in enumerate(templates):
        path = f"templates[{index}]"
        if not report.require(isinstance(template, dict), f"{path}: template must be an object"):
            continue
        template_id = template.get("id")
        valid_id = isinstance(template_id, str) and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", template_id))
        report.require(valid_id, f"{path}: invalid template id {template_id!r}")
        if valid_id:
            template_ids.append(template_id)
            template_by_id[template_id] = template
        metrics = metrics_for_steps(template.get("steps"), f"{path}.steps", pace_codes, report)
        distance = template.get("distance")
        if not report.require(isinstance(distance, dict), f"{path}: distance must be an object"):
            continue
        report.require(distance.get("closure_status") == "exact", f"{path}: closure_status must be exact")
        report.require(distance.get("expected_total_m") == metrics.total_m, f"{path}: total distance does not close ({metrics.total_m}m computed)")
        report.require(
            distance.get("expected_structured_m") == metrics.structured_m,
            f"{path}: structured distance does not close ({metrics.structured_m}m computed)",
        )
        report.require(distance.get("expected_quality_m") == metrics.quality_m, f"{path}: quality distance does not close ({metrics.quality_m}m computed)")
        report.require(0 <= metrics.quality_m <= metrics.structured_m <= metrics.total_m, f"{path}: distance classes are internally inconsistent")

    report.require(len(template_ids) == len(set(template_ids)), "template ids must be unique")
    alias_ids: list[str] = []
    for index, alias in enumerate(aliases):
        path = f"aliases[{index}]"
        if not report.require(isinstance(alias, dict), f"{path}: alias must be an object"):
            continue
        alias_id = alias.get("id")
        valid_id = isinstance(alias_id, str) and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", alias_id))
        report.require(valid_id, f"{path}: invalid alias id {alias_id!r}")
        if valid_id:
            alias_ids.append(alias_id)
        report.require(alias.get("target") in template_by_id, f"{path}: alias target does not exist")
        report.require(alias.get("selectable") is False, f"{path}: aliases must not be directly selectable")
    report.require(len(alias_ids) == len(set(alias_ids)), "alias ids must be unique")
    report.require(not (set(alias_ids) & set(template_ids)), "alias ids must not collide with template ids")

    scan_privacy(report)
    renderer = SKILL_ROOT / "scripts" / "render_catalog.py"
    rendered_check = subprocess.run(
        [sys.executable, str(renderer), "--check"],
        cwd=SKILL_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    detail = (rendered_check.stderr or rendered_check.stdout).strip().splitlines()
    report.require(
        rendered_check.returncode == 0,
        "rendered workout Markdown differs from the catalog"
        + (f": {detail[0]}" if detail else ""),
    )
    return report


RED_READINESS = (
    "current_pain_changes_gait",
    "returning_from_injury",
    "current_systemic_illness",
    "chest_pain",
    "fainting",
    "unusual_breathlessness",
)


def validate_profile_v2(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise AuditInputError("profile root must be an object")
    required = {
        "planning_preferences", "stable_weekly_distance", "unit", "desired_runs_per_week",
        "current_runs_per_week", "session_caps", "requested_hard_sessions_per_week", "effort",
        "recent_training", "availability", "race", "paces", "hard_history", "readiness",
    }
    missing = sorted(required - payload.keys())
    if missing:
        raise AuditInputError(f"profile is missing: {', '.join(missing)}")

    planning = payload["planning_preferences"]
    if not isinstance(planning, dict):
        raise AuditInputError("planning_preferences must be an object")
    if planning.get("full_12_week_plan_requested") is not True:
        raise AuditInputError("full_12_week_plan_requested must be explicitly true")
    if not isinstance(planning.get("primary_goal"), str) or not planning["primary_goal"].strip():
        raise AuditInputError("primary_goal must be a non-empty string")
    start_date = iso_date(planning.get("plan_start_date"), "planning_preferences.plan_start_date")
    if planning.get("schedule_mode") not in {"role_based", "weekday_scheduled"}:
        raise AuditInputError("schedule_mode must be role_based or weekday_scheduled")
    if planning.get("load_constraints_confirmed") is not True:
        raise AuditInputError("load_constraints_confirmed must be explicitly true")
    if planning.get("recent_quality_history_confirmed") is not True:
        raise AuditInputError("recent_quality_history_confirmed must be explicitly true")

    if payload["unit"] not in {"km", "mile"} or payload["effort"] not in EFFORT_MULTIPLIER:
        raise AuditInputError("profile unit or effort is invalid")
    if as_number(payload["stable_weekly_distance"], "stable_weekly_distance") <= 0:
        raise AuditInputError("stable_weekly_distance must be positive")
    runs = payload["desired_runs_per_week"]
    if not isinstance(runs, int) or isinstance(runs, bool) or not 2 <= runs <= 7:
        raise AuditInputError("desired_runs_per_week must be an integer from 2 to 7")
    current_runs = payload["current_runs_per_week"]
    if not isinstance(current_runs, int) or isinstance(current_runs, bool) or not 0 <= current_runs <= 7:
        raise AuditInputError("current_runs_per_week must be an integer from 0 to 7")
    requested_hard = payload["requested_hard_sessions_per_week"]
    if not isinstance(requested_hard, int) or isinstance(requested_hard, bool) or not 0 <= requested_hard <= 3:
        raise AuditInputError("requested_hard_sessions_per_week must be an integer from 0 to 3")
    caps = payload["session_caps"]
    if not isinstance(caps, dict):
        raise AuditInputError("session_caps must be an object")
    for key in ("conversational_run", "long_run", "hard_session"):
        if as_number(caps.get(key), f"session_caps.{key}") <= 0:
            raise AuditInputError(f"session_caps.{key} must be positive")

    availability = payload["availability"]
    if not isinstance(availability, dict):
        raise AuditInputError("availability must be an object")
    runnable_days = availability.get("runnable_days")
    preferred_long = availability.get("preferred_long_run_day")
    if runnable_days is not None:
        if (
            not isinstance(runnable_days, list)
            or any(not isinstance(day, str) or day not in WEEKDAYS for day in runnable_days)
            or len(runnable_days) != len(set(runnable_days))
            or len(runnable_days) < runs
        ):
            raise AuditInputError("runnable_days must contain enough unique normalized weekdays")
    if preferred_long is not None and preferred_long not in WEEKDAYS:
        raise AuditInputError("preferred_long_run_day must be a normalized weekday or null")
    if preferred_long is not None and (runnable_days is None or preferred_long not in runnable_days):
        raise AuditInputError("preferred_long_run_day must appear in runnable_days")
    if planning["schedule_mode"] == "weekday_scheduled" and runnable_days is None:
        raise AuditInputError("weekday_scheduled plans require runnable_days")

    recent = payload["recent_training"]
    if not isinstance(recent, dict):
        raise AuditInputError("recent_training must be an object")
    distances = recent.get("last_4_weeks_distance")
    hard_weeks = recent.get("last_4_weeks_hard_sessions")
    if not isinstance(distances, list) or len(distances) != 4 or any(not finite_number(x) or x < 0 for x in distances):
        raise AuditInputError("last_4_weeks_distance must contain four non-negative numbers")
    if not isinstance(hard_weeks, list) or len(hard_weeks) != 4 or any(not isinstance(x, int) or isinstance(x, bool) or not 0 <= x <= 2 for x in hard_weeks):
        raise AuditInputError("last_4_weeks_hard_sessions must contain four integers from 0 to 2")
    if distances[-1] == 0 and distances[-2] == 0:
        raise AuditInputError("the two most recent weeks contain no running")
    if as_number(recent.get("longest_single_run_last_30_days"), "longest_single_run_last_30_days") <= 0:
        raise AuditInputError("longest_single_run_last_30_days must be positive")
    continuous = recent.get("continuous_running_weeks")
    hard_frequency = recent.get("recent_hard_sessions_per_week")
    if not isinstance(continuous, int) or isinstance(continuous, bool) or continuous < 0:
        raise AuditInputError("continuous_running_weeks must be a non-negative integer")
    if not isinstance(hard_frequency, int) or isinstance(hard_frequency, bool) or not 0 <= hard_frequency <= 2:
        raise AuditInputError("recent_hard_sessions_per_week must be an integer from 0 to 2")

    paces = payload["paces"]
    if not isinstance(paces, dict) or paces.get("anchors_confirmed") is not True:
        raise AuditInputError("paces must explicitly confirm anchors")
    source_dates = paces.get("source_dates")
    source_methods = paces.get("source_methods")
    if not isinstance(source_dates, dict) or not isinstance(source_methods, dict):
        raise AuditInputError("pace source dates and methods must be objects")
    for key in PACE_KEYS:
        if key not in paces or key not in source_dates or key not in source_methods:
            raise AuditInputError(f"paces is missing confirmed field {key}")
        value = paces[key]
        source_date = source_dates[key]
        source_method = source_methods[key]
        if value is not None and (not isinstance(value, str) or PACE_PATTERN.fullmatch(value) is None):
            raise AuditInputError(f"paces.{key} is invalid")
        if source_method not in PACE_SOURCE_METHODS[key]:
            raise AuditInputError(f"paces.source_methods.{key} is invalid")
        if source_date is not None:
            iso_date(source_date, f"paces.source_dates.{key}")
        if value is not None and (source_date is None or source_method is None):
            raise AuditInputError(f"paces.{key} requires source metadata")
        if value is None and (source_date is not None or source_method is not None):
            raise AuditInputError(f"paces.{key} is missing for its source metadata")

    history = payload["hard_history"]
    if not isinstance(history, list):
        raise AuditInputError("hard_history must be an array")
    for index, item in enumerate(history):
        if not isinstance(item, dict):
            raise AuditInputError(f"hard_history[{index}] must be an object")
        if not isinstance(item.get("completed"), bool) or not isinstance(item.get("recovered_within_48h"), bool):
            raise AuditInputError(f"hard_history[{index}] completion fields must be boolean")
        if as_number(item.get("work_minutes"), f"hard_history[{index}].work_minutes") <= 0:
            raise AuditInputError(f"hard_history[{index}].work_minutes must be positive")
        if as_number(item.get("total_distance"), f"hard_history[{index}].total_distance") <= 0:
            raise AuditInputError(f"hard_history[{index}].total_distance must be positive")
        rpe = as_number(item.get("session_rpe_cr10"), f"hard_history[{index}].session_rpe_cr10")
        if not 0 <= rpe <= 10:
            raise AuditInputError(f"hard_history[{index}].session_rpe_cr10 is invalid")

    race = payload["race"]
    if not isinstance(race, dict) or not isinstance(race.get("exists"), bool):
        raise AuditInputError("race must explicitly state whether it exists")
    if any(key not in race for key in ("distance_km", "date", "plan_week")):
        raise AuditInputError("race must include distance_km, date, and plan_week")
    if race["exists"]:
        if as_number(race["distance_km"], "race.distance_km") <= 0:
            raise AuditInputError("race.distance_km must be positive")
        race_date = iso_date(race["date"], "race.date") if race["date"] is not None else None
        race_week = race["plan_week"]
        if race_week is not None and (
            not isinstance(race_week, int) or isinstance(race_week, bool) or not 1 <= race_week <= 12
        ):
            raise AuditInputError("race.plan_week must be an integer from 1 to 12")
        if race_date is None and race_week is None:
            raise AuditInputError("race.date or race.plan_week is required")
        if race_date is not None:
            mapped_week = (race_date - start_date).days // 7 + 1
            if not 1 <= mapped_week <= 12:
                raise AuditInputError("race.date must fall inside the plan")
            if race_week is not None and race_week != mapped_week:
                raise AuditInputError("race.plan_week does not match the dates")
    elif any(race[key] is not None for key in ("distance_km", "date", "plan_week")):
        raise AuditInputError("race details must be null when no race exists")

    readiness = payload["readiness"]
    readiness_keys = (*RED_READINESS, "historical_injury_without_current_symptoms")
    if not isinstance(readiness, dict) or any(not isinstance(readiness.get(key), bool) for key in readiness_keys):
        raise AuditInputError("all seven readiness fields must be boolean")
    if readiness.get("answers_confirmed") is not True:
        raise AuditInputError("readiness answers must be explicitly confirmed")
    if any(readiness[key] for key in RED_READINESS):
        raise AuditInputError("a readiness red flag is active")
    return payload


def expected_hard_count_v2(profile: dict[str, Any]) -> int:
    structural = min(2, max(0, int(profile["desired_runs_per_week"]) - 2))
    if profile["effort"] == "easy":
        structural = min(structural, 1)
    recent = profile["recent_training"]
    if int(recent["continuous_running_weeks"]) < 4:
        history_cap = 0
    elif all(int(value) >= 2 for value in recent["last_4_weeks_hard_sessions"]):
        history_cap = 2
    else:
        history_cap = 1
    return min(int(profile["requested_hard_sessions_per_week"]), structural, history_cap)


def taper_length_v2(distance_km: float) -> int:
    if distance_km <= 10:
        return 1
    if distance_km <= 25:
        return 2
    return 3


def expected_race_v2(profile: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    phases = ["deload" if week % 4 == 0 else "build" for week in range(1, 13)]
    race = profile.get("race") or {"exists": False}
    meta: dict[str, Any] = {
        "race_exists": bool(race.get("exists", False)), "race_week": None, "taper_weeks": 0,
        "available_taper_weeks": 0, "post_race_recovery_week": None,
    }
    if not meta["race_exists"]:
        return phases, meta
    distance = as_number(race.get("distance_km"), "race.distance_km")
    if race.get("plan_week") is not None:
        race_week = int(race["plan_week"])
    else:
        plan_start = iso_date(
            profile["planning_preferences"]["plan_start_date"],
            "planning_preferences.plan_start_date",
        )
        race_date = iso_date(race["date"], "race.date")
        race_week = (race_date - plan_start).days // 7 + 1
    preferred = taper_length_v2(distance)
    start = max(1, race_week - preferred + 1)
    for week in range(1, 13):
        if start <= week <= race_week:
            phases[week - 1] = "taper"
        elif max(1, start - 2) <= week < start:
            phases[week - 1] = "race_specific"
    recovery = race_week + 1 if race_week < 12 else None
    if recovery:
        for week in range(recovery, 13):
            phases[week - 1] = "deload" if week == recovery else ("deload" if (week - recovery) % 4 == 0 else "build")
    meta.update({
        "race_week": race_week, "taper_weeks": preferred, "available_taper_weeks": race_week - start + 1,
        "post_race_recovery_week": recovery, "race_distance_km": distance,
    })
    return phases, meta


def week_hard_v2(profile: dict[str, Any], base: int, phase: str, week: int, race: dict[str, Any]) -> int:
    if week == race.get("post_race_recovery_week"):
        return 0
    race_week = race.get("race_week")
    if race_week and race_week + 2 <= week <= race_week + 3:
        base = min(base, 1)
    count = min(base, 1) if phase in {"deload", "taper"} else base
    if profile["readiness"].get("historical_injury_without_current_symptoms") and week <= 4:
        count = min(count, 1)
    return count


def role_cap_v2(profile: dict[str, Any], role: str, l30: float) -> float:
    key = {"hard": "hard_session", "long": "long_run", "conversational": "conversational_run"}[role]
    return min(float(profile["session_caps"][key]), l30 * 1.10)


def audit_conversational_pace_fields(value: Any, path: str, report: AuditReport) -> None:
    """Reject invented numeric easy-pace fields anywhere in a runtime skeleton."""
    if isinstance(value, dict):
        forbidden_keys = {
            "easypace",
            "easyrunpace",
            "conversationalpace",
            "conversationalrunpace",
            "recoveryrunpace",
        }
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
            if normalized in forbidden_keys:
                report.require(
                    child == "conversational pace",
                    f"{path}.{key}: easy running must not have a numerical pace target",
                )
            audit_conversational_pace_fields(child, f"{path}.{key}", report)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            audit_conversational_pace_fields(child, f"{path}[{index}]", report)


def audit_plan_v2(profile_payload: Any, plan_payload: Any) -> AuditReport:
    profile = validate_profile_v2(profile_payload)
    report = AuditReport("plan")
    if not report.require(isinstance(plan_payload, dict), "plan root must be an object"):
        return report
    plan = plan_payload
    report.require(plan.get("schema_version") == "running-plan-skeleton.v2", "unsupported plan schema_version")
    report.require(
        plan.get("status") == "complete_12_week_skeleton",
        "plan status must identify a complete 12-week skeleton",
    )
    audit_conversational_pace_fields(plan, "plan", report)
    unit = profile["unit"]
    report.require(plan.get("input_unit") == unit, "plan input_unit differs from profile")
    scope = plan.get("plan_scope") if isinstance(plan.get("plan_scope"), dict) else {}
    expected_scope = {
        "week_count": 12,
        "full_12_week_plan_requested": True,
        "primary_goal": profile["planning_preferences"]["primary_goal"],
        "plan_start_date": profile["planning_preferences"]["plan_start_date"],
        "schedule_mode": profile["planning_preferences"]["schedule_mode"],
        "availability": profile["availability"],
    }
    for key, value in expected_scope.items():
        report.require(scope.get(key) == value, f"plan_scope.{key} differs from confirmed input")
    catalog_meta = plan.get("workout_library") if isinstance(plan.get("workout_library"), dict) else {}
    catalog = load_json(CATALOG_PATH)
    report.require(catalog_meta.get("selection_source") == "bundled_workout_catalog", "workout source is not the bundled catalog")
    report.require(catalog_meta.get("schema_version") == catalog.get("schema_version"), "workout catalog schema differs")
    report.require(catalog_meta.get("template_count") == catalog.get("template_count"), "workout catalog count differs")
    base_hard = expected_hard_count_v2(profile)
    report.require(plan.get("hard_session_count") == base_hard, "base hard-session count violates four-week evidence")
    phases, race_meta = expected_race_v2(profile)
    race = plan.get("race") if isinstance(plan.get("race"), dict) else {}
    for key, value in race_meta.items():
        report.require(race.get(key) == value, f"race.{key} differs from profile-derived value")
    rules = plan.get("rules_applied") if isinstance(plan.get("rules_applied"), dict) else {}
    expected_rules = {
        "build_default_increase": 0.05, "build_absolute_increase_cap": 0.10,
        "weekly_ceiling_multiplier": EFFORT_MULTIPLIER[profile["effort"]],
        "non_low_cap": NON_LOW_CAP[profile["effort"]], "deload_distance_fraction": 0.65,
        "post_race_recovery_fraction": 0.50, "l30_single_session_multiplier": 1.10,
        "future_weeks_assume_normal_recovery": True,
    }
    for key, value in expected_rules.items():
        report.require(rules.get(key) == value, f"rules_applied.{key} is incorrect")
    weeks = plan.get("weeks")
    if not report.require(isinstance(weeks, list) and len(weeks) == 12, "plan must contain exactly 12 weeks"):
        return report
    templates = {item["id"]: item for item in catalog["templates"]}
    initial_l30 = float(profile["recent_training"]["longest_single_run_last_30_days"])
    prior_maxima: list[float] = []
    ceiling = float(profile["stable_weekly_distance"]) * EFFORT_MULTIPLIER[profile["effort"]]
    baseline = sum(float(x) for x in profile["recent_training"]["last_4_weeks_distance"]) / 4
    previous_comparable: float | None = None
    block_peak: float | None = None
    prior_reduction_peak: float | None = None
    previous_phase: str | None = None
    structured_seen_in_block = False
    taper_weeks = [week for week, phase in enumerate(phases, start=1) if phase == "taper"]
    taper_familiar = any(
        item.get("completed")
        and item.get("recovered_within_48h")
        and item.get("dose_family") in {"continuous_threshold", "threshold_repetition", "pace_10k", "pace_hm"}
        for item in profile.get("hard_history", [])
        if isinstance(item, dict)
    )

    for index, week in enumerate(weeks):
        path = f"weeks[{index}]"
        if not report.require(isinstance(week, dict), f"{path}: week must be an object"):
            continue
        number = index + 1
        phase = phases[index]
        if phase in {"deload", "taper"}:
            structured_seen_in_block = False
        report.require(week.get("week") == number and week.get("phase") == phase, f"{path}: week number or phase is incorrect")
        report.require(week.get("unit") == unit, f"{path}: unit differs from profile")
        distance = week.get("planned_training_distance")
        if not report.require(finite_number(distance) and float(distance) >= 0, f"{path}: invalid planned distance"):
            distance = 0.0
        distance = float(distance)
        report.require(distance <= ceiling + 0.051, f"{path}: weekly effort ceiling exceeded")
        expected_hard = week_hard_v2(profile, base_hard, phase, number, race_meta)
        report.require(week.get("hard_session_count") == expected_hard, f"{path}: hard-session count is incorrect")
        hard_slots = week.get("hard_slots") if isinstance(week.get("hard_slots"), list) else []
        report.require(len(hard_slots) == expected_hard, f"{path}: hard slot count does not close")
        is_race_week = number == race_meta.get("race_week")
        training_runs = int(profile["desired_runs_per_week"]) - (1 if is_race_week else 0)
        long_count = 0 if is_race_week or training_runs <= expected_hard else 1
        conversational_count = max(0, training_runs - expected_hard - long_count)
        report.require(week.get("scheduled_training_runs") == training_runs, f"{path}: scheduled run count is incorrect")

        pool = prior_maxima[-4:]
        basis = "prior_four_plan_weeks_assuming_green_completion"
        if number <= 4:
            pool = [initial_l30, *pool]
            basis = "observed_last_30_days_and_prior_plan_weeks"
        l30 = max(pool) if pool else initial_l30
        gate = l30 * 1.10
        session_rounding_tolerance = 0.11
        rolling = week.get("rolling_l30") if isinstance(week.get("rolling_l30"), dict) else {}
        report.require(rolling.get("unit") == unit and rolling.get("basis") == basis, f"{path}: rolling-L30 unit or basis is incorrect")
        report.require(finite_number(rolling.get("reference_distance")) and abs(float(rolling["reference_distance"]) - round(l30, 1)) <= session_rounding_tolerance, f"{path}: rolling-L30 reference is incorrect")
        report.require(finite_number(rolling.get("single_session_gate")) and abs(float(rolling["single_session_gate"]) - round(gate, 1)) <= session_rounding_tolerance, f"{path}: rolling-L30 gate is incorrect")

        hard_distances: list[float] = []
        seen_candidates: set[str] = set()
        for slot_index, slot in enumerate(hard_slots):
            slot_path = f"{path}.hard_slots[{slot_index}]"
            if not report.require(isinstance(slot, dict), f"{slot_path}: slot must be an object"):
                continue
            planned = slot.get("planned_total_distance")
            report.require(finite_number(planned), f"{slot_path}: planned distance must be numeric")
            planned = float(planned) if finite_number(planned) else 0.0
            hard_distances.append(planned)
            cap = role_cap_v2(profile, "hard", l30)
            report.require(planned <= cap + session_rounding_tolerance, f"{slot_path}: hard-session or L30 cap exceeded")
            report.require(slot.get("role") == ("taper_sharpening" if phase == "taper" else "hard_session"), f"{slot_path}: role is incorrect")
            report.require(slot.get("unit") == unit, f"{slot_path}: unit differs from profile")
            report.require(finite_number(slot.get("non_low_proxy_cap")) and float(slot["non_low_proxy_cap"]) >= 0, f"{slot_path}: non-low proxy cap is invalid")
            candidates = slot.get("candidates") if isinstance(slot.get("candidates"), list) else []
            selected = slot.get("selected_template_id")
            if selected is not None:
                report.require(bool(candidates) and selected == candidates[0].get("template_id"), f"{slot_path}: selected template is not the first candidate")
                if phase == "taper":
                    report.require(taper_familiar, f"{slot_path}: taper sharpening selected without comparable familiar history")
            elif phase == "taper":
                report.warn(False, f"{slot_path}: taper sharpening is unresolved and must not be delivered as a prescribed workout")
            for candidate_index, candidate in enumerate(candidates):
                candidate_path = f"{slot_path}.candidates[{candidate_index}]"
                template = templates.get(candidate.get("template_id")) if isinstance(candidate, dict) else None
                if not report.require(template is not None, f"{candidate_path}: unknown template"):
                    continue
                report.require(template["id"] not in seen_candidates, f"{candidate_path}: candidate repeats within the week")
                seen_candidates.add(template["id"])
                expected_role = "taper_sharpening" if phase == "taper" else "hard_session"
                report.require(template.get("selection_status") == "active" and template.get("role") == expected_role, f"{candidate_path}: template is not active for this role")
                catalog_total = from_km(template["distance"]["expected_total_m"] / 1000, unit)
                catalog_non_low = from_km(template["distance"]["expected_structured_m"] / 1000, unit)
                catalog_quality = from_km(template["distance"]["expected_quality_m"] / 1000, unit)
                report.require(catalog_total <= cap + session_rounding_tolerance, f"{candidate_path}: catalog template exceeds session or L30 cap")
                report.require(candidate.get("unit") == unit and abs(float(candidate.get("planned_total_distance", -1)) - planned) <= 0.051, f"{candidate_path}: candidate allocation is inconsistent")
                report.require(finite_number(candidate.get("catalog_total_distance")) and abs(float(candidate["catalog_total_distance"]) - round(catalog_total, 1)) <= 0.051, f"{candidate_path}: catalog total differs from library")
                report.require(finite_number(candidate.get("catalog_non_low_distance")) and abs(float(candidate["catalog_non_low_distance"]) - round(catalog_non_low, 1)) <= 0.051, f"{candidate_path}: catalog non-low distance differs from library")
                report.require(finite_number(candidate.get("catalog_quality_distance")) and abs(float(candidate["catalog_quality_distance"]) - round(catalog_quality, 1)) <= 0.051, f"{candidate_path}: catalog quality distance differs from library")
                report.require(candidate.get("non_low_proxy_cap") == slot.get("non_low_proxy_cap"), f"{candidate_path}: non-low cap differs from slot")
                non_low_cap_value = float(slot.get("non_low_proxy_cap", 0))
                scaling_expected = (
                    abs(to_km(catalog_total, unit) - to_km(planned, unit)) > 0.051
                    or to_km(catalog_non_low, unit) > to_km(non_low_cap_value, unit) + 0.051
                )
                report.require(candidate.get("requires_scaling") is scaling_expected, f"{candidate_path}: requires_scaling is inaccurate")
                if phase == "taper":
                    report.require(candidate.get("requires_familiarity_check") is True and candidate.get("comparable_history_available") is taper_familiar, f"{candidate_path}: taper familiarity metadata is incorrect")

        long_run = week.get("long_run") if isinstance(week.get("long_run"), dict) else {}
        long_distance = float(long_run.get("target_distance", 0)) if finite_number(long_run.get("target_distance")) else 0.0
        report.require(long_run.get("scheduled") is bool(long_count), f"{path}: long-run scheduled flag is incorrect")
        report.require(long_distance <= role_cap_v2(profile, "long", l30) + session_rounding_tolerance, f"{path}: long-run or L30 cap exceeded")
        report.require(long_run.get("pace") == "conversational pace", f"{path}: long run must use conversational pace")
        if profile["readiness"].get("historical_injury_without_current_symptoms"):
            report.require(not long_run.get("structured_eligible") and not long_run.get("structured_planned"), f"{path}: historical-injury plan must exclude structured long runs")
        structured_candidates = long_run.get("structured_candidates") if isinstance(long_run.get("structured_candidates"), list) else []
        report.require(bool(structured_candidates) == bool(long_run.get("structured_planned")), f"{path}: structured plan flag and candidates differ")
        if structured_candidates:
            report.require(long_run.get("selected_structured_template_id") == structured_candidates[0].get("template_id"), f"{path}: structured selection is inconsistent")
            structured_allowed = (
                profile["effort"] == "hard"
                and int(profile["desired_runs_per_week"]) >= 5
                and base_hard >= 2
                and all(int(value) >= 2 for value in profile["recent_training"]["last_4_weeks_hard_sessions"])
                and phase in {"build", "race_specific"}
                and not profile["readiness"].get("historical_injury_without_current_symptoms")
                and not (race_meta.get("race_week") and race_meta["race_week"] < number <= race_meta["race_week"] + 4)
            )
            report.require(structured_allowed and not structured_seen_in_block, f"{path}: structured long run violates eligibility or block frequency")
            if previous_comparable is not None:
                report.require(distance <= previous_comparable + 0.051, f"{path}: weekly distance increased with a structured long run")
            structured_seen_in_block = True
            for candidate_index, candidate in enumerate(structured_candidates):
                candidate_path = f"{path}.long_run.structured_candidates[{candidate_index}]"
                template = templates.get(candidate.get("template_id")) if isinstance(candidate, dict) else None
                if not report.require(template is not None, f"{candidate_path}: unknown structured template"):
                    continue
                report.require(template.get("role") == "structured_long_run" and template.get("selection_status") == "active", f"{candidate_path}: invalid structured template role/status")
                catalog_total = from_km(template["distance"]["expected_total_m"] / 1000, unit)
                catalog_non_low = from_km(template["distance"]["expected_structured_m"] / 1000, unit)
                report.require(catalog_total <= role_cap_v2(profile, "long", l30) + session_rounding_tolerance, f"{candidate_path}: structured template exceeds long/L30 cap")
                report.require(finite_number(candidate.get("catalog_non_low_distance")) and abs(float(candidate["catalog_non_low_distance"]) - round(catalog_non_low, 1)) <= 0.051, f"{candidate_path}: structured non-low distance differs from library")

        conversational = week.get("conversational_runs") if isinstance(week.get("conversational_runs"), dict) else {}
        distances = conversational.get("distances") if isinstance(conversational.get("distances"), list) else []
        report.require(conversational.get("count") == conversational_count and len(distances) == conversational_count, f"{path}: conversational run count does not close")
        report.require(conversational.get("pace") == "conversational pace", f"{path}: easy runs must use conversational pace")
        for run_distance in distances:
            report.require(finite_number(run_distance) and 0 <= float(run_distance) <= role_cap_v2(profile, "conversational", l30) + session_rounding_tolerance, f"{path}: conversational-run or L30 cap exceeded")

        non_low = week.get("non_low_proxy") if isinstance(week.get("non_low_proxy"), dict) else {}
        budget = round(distance * NON_LOW_CAP[profile["effort"]], 1)
        report.require(non_low.get("cap_ratio") == NON_LOW_CAP[profile["effort"]], f"{path}: non-low cap ratio is incorrect")
        report.require(finite_number(non_low.get("budget_distance")) and abs(float(non_low["budget_distance"]) - budget) <= 0.11, f"{path}: non-low budget is incorrect")
        hard_caps = non_low.get("hard_slot_caps") if isinstance(non_low.get("hard_slot_caps"), list) else []
        report.require(len(hard_caps) == len(hard_slots), f"{path}: non-low hard-slot cap count is incorrect")
        for slot, cap_value in zip(hard_slots, hard_caps):
            report.require(slot.get("non_low_proxy_cap") == cap_value, f"{path}: non-low slot cap fields differ")
        structured_allocation = non_low.get("structured_long_allocation")
        report.require(finite_number(structured_allocation) and float(structured_allocation) >= 0, f"{path}: structured non-low allocation is invalid")
        if finite_number(structured_allocation) and all(finite_number(value) for value in hard_caps):
            report.require(sum(float(value) for value in hard_caps) + float(structured_allocation) <= float(non_low.get("budget_distance", 0)) + 0.21, f"{path}: non-low allocations exceed weekly budget")
        report.require(week.get("quality_stimulus_count_excluding_goal_race") == expected_hard + (1 if structured_candidates else 0), f"{path}: quality-stimulus count is incorrect")

        computed_sum = sum(hard_distances) + long_distance + sum(float(x) for x in distances if finite_number(x))
        closure = week.get("distance_closure") if isinstance(week.get("distance_closure"), dict) else {}
        report.require(abs(computed_sum - distance) <= 0.051, f"{path}: session distances do not close to weekly distance")
        report.require(finite_number(closure.get("sum")) and abs(float(closure["sum"]) - computed_sum) <= 0.051, f"{path}: distance_closure.sum is incorrect")
        report.require(closure.get("difference") == 0.0 and closure.get("planned") == distance, f"{path}: declared distance closure failed")
        capacity = expected_hard * role_cap_v2(profile, "hard", l30) + long_count * role_cap_v2(profile, "long", l30) + conversational_count * role_cap_v2(profile, "conversational", l30)
        report.require(distance <= capacity + rounding_tolerance(unit, training_runs), f"{path}: aggregate session capacity exceeded")
        if number == 1:
            exposure_increase = (
                int(profile["requested_hard_sessions_per_week"]) > int(profile["recent_training"]["recent_hard_sessions_per_week"])
                or int(profile["desired_runs_per_week"]) > int(profile["current_runs_per_week"])
            )
            baseline_limit = baseline if exposure_increase else baseline * 1.10
            report.require(distance <= min(baseline_limit, ceiling, capacity) + 0.051, f"{path}: week-one baseline/exposure cap exceeded")
        if phase in {"build", "race_specific"}:
            if previous_phase == "deload" and prior_reduction_peak is not None:
                report.require(distance <= prior_reduction_peak + 0.051, f"{path}: first post-deload week creates a new high")
            if previous_comparable is not None:
                report.require(distance <= previous_comparable * 1.10 + 0.051, f"{path}: comparable build grows by more than 10%")
            previous_comparable = distance
            block_peak = distance if block_peak is None else max(block_peak, distance)
        elif phase == "deload" and block_peak is not None:
            fraction = 0.50 if number == race_meta.get("post_race_recovery_week") else 0.65
            expected_reduction = min(block_peak * fraction, ceiling, capacity)
            report.require(abs(distance - expected_reduction) <= 0.21, f"{path}: deload/post-race volume is not near its required fraction")
            if number == race_meta.get("post_race_recovery_week"):
                prior_reduction_peak = distance
                block_peak = distance
                previous_comparable = distance
            else:
                prior_reduction_peak = block_peak
        if phase == "taper":
            report.require(not long_run.get("structured_planned") and expected_hard <= 1, f"{path}: taper contains excess quality")
            if block_peak is not None and number in taper_weeks:
                factors = {1: [0.50], 2: [0.65, 0.50], 3: [0.70, 0.55, 0.45]}[len(taper_weeks)]
                expected_taper = min(block_peak * factors[taper_weeks.index(number)], ceiling, capacity)
                report.require(abs(distance - expected_taper) <= 0.21, f"{path}: taper volume does not match the staged reduction")

        formal = week.get("formal_race_separate")
        if is_race_week:
            report.require(isinstance(formal, dict), f"{path}: formal race must be displayed separately")
            if isinstance(formal, dict):
                report.require(formal.get("distance_km") == race_meta["race_distance_km"], f"{path}: formal race distance is incorrect")
                report.require(formal.get("included_in_planned_training_distance") is False and formal.get("replaces_ordinary_long_run") is True, f"{path}: formal race accounting is incorrect")
        else:
            report.require(formal is None, f"{path}: formal race appears outside race week")
        report.require(
            week.get("assumes_normal_recovery") is (number > 1),
            f"{path}: normal-recovery assumption is incorrect",
        )
        report.require(
            week.get("continuation_condition") == ("continue_only_with_normal_recovery" if number > 1 else None),
            f"{path}: continuation condition is incorrect",
        )

        maximum = max([*hard_distances, long_distance, *(float(x) for x in distances if finite_number(x))], default=0.0)
        report.require(maximum <= gate + session_rounding_tolerance, f"{path}: maximum planned session exceeds rolling L30 gate")
        prior_maxima.append(maximum)
        previous_phase = phase
    return report


def print_report(report: AuditReport, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        return
    print(f"{'PASS' if report.passed else 'FAIL'} {report.scope}: {report.checks} checks")
    for error in report.errors:
        print(f"ERROR: {error}")
    for warning in report.warnings:
        print(f"WARNING: {warning}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("bundle", help="Audit the static catalog, AST closure, pace registry, and privacy boundary")
    for command in ("plan", "skeleton"):
        child = subparsers.add_parser(command, help="Audit a generated running-plan-skeleton.v2 document")
        child.add_argument("--profile", required=True, type=Path, help="Runtime athlete input outside the plugin repository")
        child.add_argument("--plan", required=True, type=Path, help="Generated skeleton outside the plugin repository")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.command == "bundle":
            report = audit_bundle()
        else:
            if is_inside_plugin_repo(args.profile) or is_inside_plugin_repo(args.plan):
                raise AuditInputError(
                    "runtime athlete inputs and generated plans must remain outside the entire plugin repository"
                )
            profile = load_json(args.profile)
            plan = load_json(args.plan)
            report = audit_plan_v2(profile, plan)
    except AuditInputError as exc:
        print(f"INPUT_ERROR: {exc}", file=sys.stderr)
        return 2
    print_report(report, args.json)
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
