#!/usr/bin/env python3
"""Build a deterministic, auditable 12-week running-plan skeleton."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import tempfile
from datetime import date
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = SKILL_ROOT.parents[1]
CATALOG_PATH = SKILL_ROOT / "references" / "workout-catalog.json"

KM_PER_MILE = 1.609344
EFFORT_MULTIPLIER = {"easy": 1.00, "medium": 1.10, "hard": 1.20}
NON_LOW_CAP = {"easy": 0.15, "medium": 0.20, "hard": 0.25}
DOSE_RANGES = {
    "short_repetition": {"novel": (6, 10), "adapted": (10, 15), "advanced": (12, 20)},
    "long_interval": {"novel": (8, 12), "adapted": (12, 18), "advanced": (15, 25)},
    "mixed_interval": {"novel": (6, 10), "adapted": (10, 15), "advanced": (12, 20)},
    "continuous_threshold": {"novel": (12, 20), "adapted": (20, 30), "advanced": (25, 40)},
    "threshold_repetition": {"novel": (15, 25), "adapted": (25, 35), "advanced": (30, 45)},
    "pace_10k": {"novel": (12, 20), "adapted": (20, 30), "advanced": (25, 35)},
    "pace_hm": {"novel": (15, 25), "adapted": (25, 40), "advanced": (35, 50)},
}
RED_READINESS_FLAGS = (
    "current_pain_changes_gait",
    "returning_from_injury",
    "current_systemic_illness",
    "chest_pain",
    "fainting",
    "unusual_breathlessness",
)
PACE_KEYS = ("pace_3k", "pace_5k", "pace_10k", "pace_lt", "pace_hm")
PACE_PATTERN = re.compile(r"^[0-9]{1,2}:[0-5][0-9]/(km|mile)$")
HARD_DOSE_FAMILIES = {
    "short_repetition",
    "long_interval",
    "mixed_interval",
    "continuous_threshold",
    "threshold_repetition",
    "pace_10k",
    "pace_hm",
}
PACE_SOURCE_METHODS = {
    "pace_3k": {"race", "standardized_tt", "repeated_training", "device", None},
    "pace_5k": {"race", "standardized_tt", "repeated_training", "device", None},
    "pace_10k": {"race", "standardized_tt", "repeated_training", "estimate", None},
    "pace_lt": {"lab", "standardized_30min_tt", "repeated_training", "device", None},
    "pace_hm": {"race", "repeated_race_pace_blocks", "estimate", None},
}
TAPER_FAMILIAR_FAMILIES = {
    "continuous_threshold",
    "threshold_repetition",
    "pace_10k",
    "pace_hm",
}
WEEKDAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}
SCHEDULE_MODES = {"role_based", "weekday_scheduled"}


class InputError(ValueError):
    """Raised when runtime input cannot safely produce the requested skeleton."""


def is_inside_plugin_repo(path: Path) -> bool:
    try:
        path.resolve().relative_to(PLUGIN_ROOT.resolve())
        return True
    except ValueError:
        return False


def load_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, IsADirectoryError) as exc:
        raise InputError(f"JSON file not found or not readable: {path}") from exc
    except OSError as exc:
        raise InputError(f"Could not read JSON file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"JSON root must be an object: {path}")
    return value


def require(mapping: dict, key: str):
    if not isinstance(mapping, dict) or key not in mapping:
        raise InputError(f"Missing required field: {key}")
    return mapping[key]


def finite_number(value, field: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    if isinstance(value, bool):
        raise InputError(f"{field} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise InputError(f"{field} must be a number") from exc
    if not math.isfinite(number):
        raise InputError(f"{field} must be finite")
    if positive and number <= 0:
        raise InputError(f"{field} must be positive")
    if nonnegative and number < 0:
        raise InputError(f"{field} cannot be negative")
    return number


def bounded_int(value, field: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise InputError(f"{field} must be an integer between {low} and {high}")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise InputError(f"{field} must be an integer between {low} and {high}") from exc
    try:
        exact = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise InputError(f"{field} must be an integer between {low} and {high}") from exc
    if not math.isfinite(exact) or number != exact or not low <= number <= high:
        raise InputError(f"{field} must be an integer between {low} and {high}")
    return number


def iso_date(value, field: str) -> date:
    if not isinstance(value, str):
        raise InputError(f"{field} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"{field} must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise InputError(f"{field} must use YYYY-MM-DD")
    return parsed


def validate_profile(profile: dict) -> None:
    """Validate safety-critical planning fields, not the schema's full JSON vocabulary."""

    for key in (
        "planning_preferences",
        "stable_weekly_distance",
        "unit",
        "desired_runs_per_week",
        "current_runs_per_week",
        "session_caps",
        "requested_hard_sessions_per_week",
        "effort",
        "recent_training",
        "availability",
        "race",
        "paces",
        "hard_history",
        "readiness",
    ):
        require(profile, key)

    planning = profile["planning_preferences"]
    if not isinstance(planning, dict):
        raise InputError("planning_preferences must be an object")
    if require(planning, "full_12_week_plan_requested") is not True:
        raise InputError("planning_preferences.full_12_week_plan_requested must be explicitly true")
    goal = require(planning, "primary_goal")
    if not isinstance(goal, str) or not goal.strip():
        raise InputError("planning_preferences.primary_goal must be a non-empty string")
    iso_date(require(planning, "plan_start_date"), "planning_preferences.plan_start_date")
    schedule_mode = require(planning, "schedule_mode")
    if schedule_mode not in SCHEDULE_MODES:
        raise InputError("planning_preferences.schedule_mode must be role_based or weekday_scheduled")
    for key in ("load_constraints_confirmed", "recent_quality_history_confirmed"):
        if require(planning, key) is not True:
            raise InputError(f"planning_preferences.{key} must be explicitly true")

    finite_number(profile["stable_weekly_distance"], "stable_weekly_distance", positive=True)
    if profile["unit"] not in {"km", "mile"}:
        raise InputError("unit must be km or mile")
    if profile["effort"] not in EFFORT_MULTIPLIER:
        raise InputError("effort must be easy, medium, or hard")
    bounded_int(profile["desired_runs_per_week"], "desired_runs_per_week", 2, 7)
    bounded_int(profile["current_runs_per_week"], "current_runs_per_week", 0, 7)
    bounded_int(profile["requested_hard_sessions_per_week"], "requested_hard_sessions_per_week", 0, 3)

    caps = profile["session_caps"]
    if not isinstance(caps, dict):
        raise InputError("session_caps must be an object")
    for key in ("conversational_run", "long_run", "hard_session"):
        finite_number(require(caps, key), f"session_caps.{key}", positive=True)

    availability = profile["availability"]
    if not isinstance(availability, dict):
        raise InputError("availability must be an object")
    runnable_days = require(availability, "runnable_days")
    preferred_long_run_day = require(availability, "preferred_long_run_day")
    if runnable_days is not None:
        if (
            not isinstance(runnable_days, list)
            or any(not isinstance(day, str) or day not in WEEKDAYS for day in runnable_days)
            or len(runnable_days) != len(set(runnable_days))
        ):
            raise InputError("availability.runnable_days must contain unique normalized weekdays")
        if len(runnable_days) < int(profile["desired_runs_per_week"]):
            raise InputError("availability.runnable_days cannot fit desired_runs_per_week")
    if preferred_long_run_day is not None and preferred_long_run_day not in WEEKDAYS:
        raise InputError("availability.preferred_long_run_day must be a normalized weekday or null")
    if preferred_long_run_day is not None and (
        runnable_days is None or preferred_long_run_day not in runnable_days
    ):
        raise InputError("availability.preferred_long_run_day must appear in runnable_days")
    if schedule_mode == "weekday_scheduled" and runnable_days is None:
        raise InputError("weekday_scheduled plans require availability.runnable_days")

    recent = profile["recent_training"]
    if not isinstance(recent, dict):
        raise InputError("recent_training must be an object")
    weeks = require(recent, "last_4_weeks_distance")
    if not isinstance(weeks, list) or len(weeks) != 4:
        raise InputError("recent_training.last_4_weeks_distance must contain exactly four values")
    validated_weeks = [
        finite_number(value, f"recent_training.last_4_weeks_distance[{index}]", nonnegative=True)
        for index, value in enumerate(weeks)
    ]
    finite_number(
        require(recent, "longest_single_run_last_30_days"),
        "recent_training.longest_single_run_last_30_days",
        positive=True,
    )
    bounded_int(require(recent, "continuous_running_weeks"), "recent_training.continuous_running_weeks", 0, 10000)
    bounded_int(require(recent, "recent_hard_sessions_per_week"), "recent_training.recent_hard_sessions_per_week", 0, 2)
    hard_weeks = require(recent, "last_4_weeks_hard_sessions")
    if not isinstance(hard_weeks, list) or len(hard_weeks) != 4:
        raise InputError("recent_training.last_4_weeks_hard_sessions must contain exactly four values")
    for index, value in enumerate(hard_weeks):
        bounded_int(value, f"recent_training.last_4_weeks_hard_sessions[{index}]", 0, 2)
    if validated_weeks[-1] == 0 and validated_weeks[-2] == 0:
        raise InputError("The two most recent weeks contain no running; use a base/return-to-run workflow")
    if "last_4_weeks_minutes" in recent:
        minutes = recent["last_4_weeks_minutes"]
        if not isinstance(minutes, list) or len(minutes) != 4:
            raise InputError("recent_training.last_4_weeks_minutes must contain exactly four values")
        for index, value in enumerate(minutes):
            finite_number(value, f"recent_training.last_4_weeks_minutes[{index}]", nonnegative=True)

    readiness = profile["readiness"]
    if not isinstance(readiness, dict):
        raise InputError("readiness must be an object")
    if require(readiness, "answers_confirmed") is not True:
        raise InputError("readiness.answers_confirmed must be explicitly true")
    for key in RED_READINESS_FLAGS + ("historical_injury_without_current_symptoms",):
        value = require(readiness, key)
        if not isinstance(value, bool):
            raise InputError(f"readiness.{key} must be boolean")
    active_red = [key for key in RED_READINESS_FLAGS if readiness.get(key, False)]
    if active_red:
        raise InputError(
            "Ordinary plan generation is out of scope because readiness red flags are active: "
            + ", ".join(active_red)
        )

    paces = profile["paces"]
    if not isinstance(paces, dict):
        raise InputError("paces must be an object")
    if require(paces, "anchors_confirmed") is not True:
        raise InputError("paces.anchors_confirmed must be explicitly true")
    dates = require(paces, "source_dates")
    methods = require(paces, "source_methods")
    if not isinstance(dates, dict) or not isinstance(methods, dict):
        raise InputError("paces.source_dates and paces.source_methods must be objects")
    for key in PACE_KEYS:
        value = require(paces, key)
        source_date = require(dates, key)
        source_method = require(methods, key)
        if value is not None and (not isinstance(value, str) or PACE_PATTERN.fullmatch(value) is None):
            raise InputError(f"paces.{key} must match MM:SS/km or MM:SS/mile")
        if source_method not in PACE_SOURCE_METHODS[key]:
            allowed = sorted(str(item) for item in PACE_SOURCE_METHODS[key])
            raise InputError(f"paces.source_methods.{key} must be one of: {', '.join(allowed)}")
        if source_date is not None:
            iso_date(source_date, f"paces.source_dates.{key}")
        if value is not None and (source_date is None or source_method is None):
            raise InputError(f"paces.{key} requires a source date and method")
        if value is None and (source_date is not None or source_method is not None):
            raise InputError(f"paces.{key} must be present when its source metadata is present")

    history = profile["hard_history"]
    if not isinstance(history, list):
        raise InputError("hard_history must be an array")
    for index, item in enumerate(history):
        if not isinstance(item, dict):
            raise InputError(f"hard_history[{index}] must be an object")
        for key in (
            "dose_family",
            "work_minutes",
            "total_distance",
            "completed",
            "session_rpe_cr10",
            "recovered_within_48h",
        ):
            require(item, key)
        if item["dose_family"] not in HARD_DOSE_FAMILIES:
            raise InputError(f"hard_history[{index}].dose_family is not a supported enum value")
        finite_number(item["work_minutes"], f"hard_history[{index}].work_minutes", positive=True)
        finite_number(item["total_distance"], f"hard_history[{index}].total_distance", positive=True)
        rpe = finite_number(item["session_rpe_cr10"], f"hard_history[{index}].session_rpe_cr10", nonnegative=True)
        if rpe > 10:
            raise InputError(f"hard_history[{index}].session_rpe_cr10 cannot exceed 10")
        for key in ("completed", "recovered_within_48h"):
            if not isinstance(item[key], bool):
                raise InputError(f"hard_history[{index}].{key} must be boolean")

    race = profile["race"]
    if not isinstance(race, dict) or not isinstance(require(race, "exists"), bool):
        raise InputError("race must be an object with a boolean exists field")
    for key in ("distance_km", "date", "plan_week"):
        require(race, key)
    if race["exists"]:
        finite_number(race["distance_km"], "race.distance_km", positive=True)
        race_date = iso_date(race["date"], "race.date") if race["date"] is not None else None
        race_week = (
            bounded_int(race["plan_week"], "race.plan_week", 1, 12)
            if race["plan_week"] is not None
            else None
        )
        if race_date is None and race_week is None:
            raise InputError("race.date or race.plan_week is required when race.exists is true")
        if race_date is not None:
            start = iso_date(planning["plan_start_date"], "planning_preferences.plan_start_date")
            mapped_week = (race_date - start).days // 7 + 1
            if not 1 <= mapped_week <= 12:
                raise InputError("race.date must fall within the requested 12-week plan")
            if race_week is not None and race_week != mapped_week:
                raise InputError("race.plan_week does not match race.date and plan_start_date")
    elif any(race[key] is not None for key in ("distance_km", "date", "plan_week")):
        raise InputError("race details must be null when race.exists is false")


def to_km(value: float, unit: str) -> float:
    return float(value) * (KM_PER_MILE if unit == "mile" else 1.0)


def from_km(value: float, unit: str) -> float:
    return value / (KM_PER_MILE if unit == "mile" else 1.0)


def round_distance(value: float) -> float:
    return round(value + 1e-9, 1)


def successful_history(profile: dict, family: str | None = None) -> list[dict]:
    return [
        item
        for item in profile.get("hard_history", [])
        if item.get("completed")
        and item.get("recovered_within_48h")
        and (family is None or item.get("dose_family") == family)
    ]


def taper_familiar_history(profile: dict) -> list[dict]:
    return [
        item
        for item in successful_history(profile)
        if item.get("dose_family") in TAPER_FAMILIAR_FAMILIES
    ]


def determine_hard_count(profile: dict) -> tuple[int, list[str]]:
    runs = int(profile["desired_runs_per_week"])
    effort = profile["effort"]
    requested = int(profile["requested_hard_sessions_per_week"])
    recent = profile["recent_training"]
    structural = min(2, max(0, runs - 2))
    if effort == "easy":
        structural = min(structural, 1)
    continuous = int(recent["continuous_running_weeks"])
    if continuous < 4:
        history_cap = 0
    elif all(int(value) >= 2 for value in recent["last_4_weeks_hard_sessions"]):
        history_cap = 2
    else:
        history_cap = 1
    actual = min(requested, structural, history_cap)
    warnings = []
    if actual < requested:
        warnings.append(f"Requested {requested} hard sessions/week; conservative eligibility permits {actual}.")
    if profile["readiness"].get("historical_injury_without_current_symptoms", False) and actual > 1:
        warnings.append("Historical injury precaution limits weeks 1–4 to one hard session; current symptoms still require stopping.")
    return actual, warnings


def experience_level(profile: dict) -> str:
    recent = profile["recent_training"]
    continuous = int(recent["continuous_running_weeks"])
    hard = int(recent["recent_hard_sessions_per_week"])
    history = successful_history(profile)
    if continuous >= 12 and hard >= 2 and len(history) >= 4:
        return "advanced"
    if continuous >= 8 and hard >= 1 and len(history) >= 4:
        return "adapted"
    return "novel"


def taper_length(race_distance_km: float) -> int:
    if race_distance_km <= 10:
        return 1
    if race_distance_km <= 25:
        return 2
    return 3


def create_phases(profile: dict) -> tuple[list[str], dict]:
    race = profile.get("race") or {"exists": False}
    meta = {
        "race_exists": bool(race.get("exists", False)),
        "race_week": None,
        "taper_weeks": 0,
        "available_taper_weeks": 0,
        "post_race_recovery_week": None,
    }
    phases = ["deload" if week % 4 == 0 else "build" for week in range(1, 13)]
    if not meta["race_exists"]:
        return phases, meta

    distance = float(race["distance_km"])
    if race.get("plan_week") is not None:
        race_week = int(race["plan_week"])
    else:
        start = iso_date(
            profile["planning_preferences"]["plan_start_date"],
            "planning_preferences.plan_start_date",
        )
        race_date = iso_date(race["date"], "race.date")
        race_week = (race_date - start).days // 7 + 1
    taper_weeks = taper_length(distance)
    taper_start = max(1, race_week - taper_weeks + 1)
    for week in range(1, 13):
        if taper_start <= week <= race_week:
            phases[week - 1] = "taper"
        elif max(1, taper_start - 2) <= week < taper_start:
            phases[week - 1] = "race_specific"
    post_race_recovery_week = race_week + 1 if race_week < 12 else None
    if post_race_recovery_week:
        # Restart the 3+1 rhythm after the goal race. This avoids accidentally
        # retaining a calendar deload immediately after the recovery week.
        for week in range(post_race_recovery_week, 13):
            offset = week - post_race_recovery_week
            phases[week - 1] = "deload" if offset % 4 == 0 else "build"
    meta.update(
        {
            "race_week": race_week,
            "taper_weeks": taper_weeks,
            "available_taper_weeks": race_week - taper_start + 1,
            "post_race_recovery_week": post_race_recovery_week,
            "race_distance_km": distance,
        }
    )
    return phases, meta


def week_hard_count(profile: dict, base_count: int, phase: str, week: int, race_meta: dict) -> int:
    if week == race_meta.get("post_race_recovery_week"):
        return 0
    race_week = race_meta.get("race_week")
    if race_week and race_week + 2 <= week <= race_week + 3:
        base_count = min(base_count, 1)
    count = min(base_count, 1) if phase in {"deload", "taper"} else base_count
    if profile["readiness"].get("historical_injury_without_current_symptoms", False) and week <= 4:
        count = min(count, 1)
    return count


def session_counts(profile: dict, hard_count: int, *, include_long: bool, race_week: bool) -> tuple[int, int, int]:
    training_runs = int(profile["desired_runs_per_week"]) - (1 if race_week else 0)
    training_runs = max(0, training_runs)
    hard_count = min(hard_count, training_runs)
    long_count = 1 if include_long and training_runs > hard_count else 0
    conversational_count = max(0, training_runs - hard_count - long_count)
    return training_runs, long_count, conversational_count


def role_cap_km(profile: dict, role: str, l30_reference_km: float) -> float:
    unit = profile["unit"]
    cap_key = {
        "hard": "hard_session",
        "long": "long_run",
        "conversational": "conversational_run",
    }[role]
    return min(to_km(profile["session_caps"][cap_key], unit), l30_reference_km * 1.10)


def session_capacity_km(
    profile: dict,
    hard_count: int,
    l30_reference_km: float | None = None,
    *,
    include_long: bool = True,
    race_week: bool = False,
) -> float:
    if l30_reference_km is None:
        l30_reference_km = to_km(
            profile["recent_training"]["longest_single_run_last_30_days"], profile["unit"]
        )
    _, long_count, conversational_count = session_counts(
        profile, hard_count, include_long=include_long, race_week=race_week
    )
    return (
        hard_count * role_cap_km(profile, "hard", l30_reference_km)
        + long_count * role_cap_km(profile, "long", l30_reference_km)
        + conversational_count * role_cap_km(profile, "conversational", l30_reference_km)
    )


def rolling_l30_reference(initial_l30_km: float, prior_week_maxima_km: list[float], week: int) -> tuple[float, str]:
    # Four plan weeks approximate 28 days. The pre-plan observation expires after
    # week four instead of silently authorizing larger sessions for all 12 weeks.
    candidates = prior_week_maxima_km[-4:]
    if week <= 4:
        candidates = [initial_l30_km, *candidates]
        basis = "observed_last_30_days_and_prior_plan_weeks"
    else:
        basis = "prior_four_plan_weeks_assuming_green_completion"
    if not candidates:
        return initial_l30_km, "observed_last_30_days"
    return max(candidates), basis


def progression_distance_km(
    profile: dict,
    *,
    week: int,
    phase: str,
    capacity_km: float,
    previous_build_km: float,
    block_peak_km: float,
    last_phase: str | None,
    hold_for_structured_long: bool,
    post_race_recovery: bool,
    taper_position: int | None,
    taper_count: int,
) -> float:
    unit = profile["unit"]
    base_km = statistics.mean(to_km(value, unit) for value in profile["recent_training"]["last_4_weeks_distance"])
    ceiling_km = to_km(profile["stable_weekly_distance"], unit) * EFFORT_MULTIPLIER[profile["effort"]]
    hard_increase = int(profile["requested_hard_sessions_per_week"]) > int(
        profile["recent_training"]["recent_hard_sessions_per_week"]
    )
    frequency_increase = int(profile["desired_runs_per_week"]) > int(profile["current_runs_per_week"])

    if post_race_recovery:
        planned = block_peak_km * 0.50
    elif phase == "deload":
        planned = block_peak_km * 0.65
    elif phase == "taper":
        factors = {
            1: [0.50],
            2: [0.65, 0.50],
            3: [0.70, 0.55, 0.45],
        }[max(1, min(3, taper_count))]
        planned = block_peak_km * factors[taper_position or 0]
    elif week == 1 and (hard_increase or frequency_increase):
        planned = base_km
    elif last_phase == "deload":
        planned = block_peak_km
    elif hold_for_structured_long:
        planned = previous_build_km
    else:
        planned = previous_build_km * 1.05
    return max(0.0, min(planned, ceiling_km, capacity_km))


def _distribute_evenly(items: list[dict], amount: float) -> float:
    remaining = amount
    active = [item for item in items if item["allocation_km"] + 1e-12 < item["cap_km"]]
    while remaining > 1e-10 and active:
        share = remaining / len(active)
        used = 0.0
        next_active = []
        for item in active:
            room = item["cap_km"] - item["allocation_km"]
            addition = min(room, share)
            item["allocation_km"] += addition
            used += addition
            if room - addition > 1e-10:
                next_active.append(item)
        if used <= 1e-12:
            break
        remaining -= used
        active = next_active
    return remaining


def allocate_sessions_km(
    profile: dict,
    total_km: float,
    hard_count: int,
    l30_reference_km: float,
    *,
    phase: str,
    include_long: bool,
    race_week: bool,
) -> list[dict]:
    training_runs, long_count, conversational_count = session_counts(
        profile, hard_count, include_long=include_long, race_week=race_week
    )
    roles: list[dict] = []
    for index in range(hard_count):
        roles.append({"role": "hard", "index": index + 1, "cap_km": role_cap_km(profile, "hard", l30_reference_km)})
    if long_count:
        roles.append({"role": "long", "index": 1, "cap_km": role_cap_km(profile, "long", l30_reference_km)})
    for index in range(conversational_count):
        roles.append(
            {
                "role": "conversational",
                "index": index + 1,
                "cap_km": role_cap_km(profile, "conversational", l30_reference_km),
            }
        )
    if len(roles) != training_runs:
        raise InputError("Internal session-count closure failed")
    if total_km > sum(item["cap_km"] for item in roles) + 1e-8:
        raise InputError("Planned weekly distance exceeds the combined single-session caps")

    long_weight = 0.25 if phase in {"deload", "taper"} else (0.30 if training_runs >= 5 else 0.35)
    hard_total_weight = 0.0 if hard_count == 0 else (0.22 if hard_count == 1 else 0.36)
    if phase == "taper" and hard_count:
        hard_total_weight = 0.25
    if not long_count:
        long_weight = 0.0
    non_conversational_weight = long_weight + hard_total_weight
    conversational_weight = max(0.0, 1.0 - non_conversational_weight) if conversational_count else 0.0
    raw_weights = []
    for item in roles:
        if item["role"] == "hard":
            weight = hard_total_weight / hard_count
        elif item["role"] == "long":
            weight = long_weight
        else:
            weight = conversational_weight / conversational_count
        raw_weights.append(weight)
    weight_sum = sum(raw_weights)
    if weight_sum <= 0:
        raw_weights = [1.0 / len(roles)] * len(roles)
    else:
        raw_weights = [weight / weight_sum for weight in raw_weights]

    for item, weight in zip(roles, raw_weights):
        item["allocation_km"] = min(item["cap_km"], total_km * weight)
    remaining = total_km - sum(item["allocation_km"] for item in roles)
    for role in ("conversational", "long", "hard"):
        remaining = _distribute_evenly([item for item in roles if item["role"] == role], remaining)
    if remaining > 1e-7:
        raise InputError("Could not close the weekly distance within session caps")
    return roles


def quantize_allocations(roles: list[dict], total_km: float, unit: str) -> tuple[list[dict], float]:
    target_ticks = round(from_km(total_km, unit) * 10)
    cap_ticks = [math.floor(from_km(item["cap_km"], unit) * 10 + 1e-9) for item in roles]
    target_ticks = min(target_ticks, sum(cap_ticks))
    exact_ticks = [from_km(item["allocation_km"], unit) * 10 for item in roles]
    ticks = [min(cap, math.floor(value + 1e-9)) for value, cap in zip(exact_ticks, cap_ticks)]
    remaining = target_ticks - sum(ticks)
    priority = {"conversational": 0, "long": 1, "hard": 2}
    while remaining > 0:
        candidates = [index for index, cap in enumerate(cap_ticks) if ticks[index] < cap]
        if not candidates:
            break
        index = min(
            candidates,
            key=lambda candidate: (
                priority[roles[candidate]["role"]],
                -(exact_ticks[candidate] - ticks[candidate]),
                roles[candidate]["index"],
            ),
        )
        ticks[index] += 1
        remaining -= 1
    if remaining:
        raise InputError("Could not round session distances without exceeding a cap")
    rendered = []
    for item, tick in zip(roles, ticks):
        rendered.append(
            {
                **item,
                "distance": tick / 10,
                "distance_km": to_km(tick / 10, unit),
                "cap": round_distance(from_km(item["cap_km"], unit)),
            }
        )
    return rendered, target_ticks / 10


def template_allowed(
    template: dict,
    profile: dict,
    phase: str,
    level: str,
    session_limit_m: int,
) -> bool:
    if template["selection_status"] != "active":
        return False
    expected_role = "taper_sharpening" if phase == "taper" else "hard_session"
    if template["role"] != expected_role:
        return False
    if template["distance"]["expected_total_m"] > session_limit_m:
        return False
    difficulty = template["difficulty"]
    if level == "novel" and difficulty != "standard":
        return False
    if level == "adapted" and difficulty == "high_volume":
        return False
    effort = profile["effort"]
    if phase != "taper" and effort == "easy":
        if difficulty != "standard" or "medium" not in template["effort_fit"]:
            return False
    elif effort not in template["effort_fit"]:
        return False
    if (
        template.get("numeric_pace_required", False)
        and available_anchor(template, profile) is None
        and not template.get("rpe_fallback", False)
    ):
        return False
    if phase == "race_specific":
        return bool({"race_specific", "build"} & set(template["phase_fit"]))
    return phase in template["phase_fit"]


def rotate(values: list[str], offset: int) -> list[str]:
    if not values:
        return values
    offset %= len(values)
    return values[offset:] + values[:offset]


def family_rotation(week: int, slot: int, hard_count: int, phase: str) -> list[str]:
    if phase == "taper":
        return ["taper_sharpening"]
    speed = rotate(["long_interval", "mixed_interval", "short_repetition"], week - 1)
    threshold = rotate(["threshold_repetition", "continuous_threshold"], week - 1)
    if hard_count == 1:
        return threshold + speed if week % 2 else speed + threshold
    return speed + threshold if slot == 0 else threshold + speed


def available_anchor(template: dict, profile: dict) -> str | None:
    paces = profile.get("paces") or {}
    return next((anchor for anchor in template.get("preferred_numeric_anchors", []) if paces.get(anchor)), None)


def shortlist_templates(
    catalog: dict,
    profile: dict,
    phase: str,
    level: str,
    week: int,
    hard_targets_km: list[float],
    non_low_caps_m: list[int],
    l30_reference_km: float,
    recent_primary_ids: list[str],
) -> list[list[dict]]:
    unit = profile["unit"]
    hard_user_cap_km = to_km(profile["session_caps"]["hard_session"], unit)
    session_limit_m = round(min(hard_user_cap_km, l30_reference_km * 1.10) * 1000)
    allowed = [
        template
        for template in catalog["templates"]
        if template_allowed(template, profile, phase, level, session_limit_m)
    ]
    used_candidate_ids: set[str] = set()
    results: list[list[dict]] = []
    for slot, (target_km, non_low_cap_m) in enumerate(zip(hard_targets_km, non_low_caps_m)):
        preferred = family_rotation(week, slot, len(hard_targets_km), phase)
        alphabetical = sorted(template["id"] for template in allowed)
        rotated = rotate(alphabetical, (week - 1) * 2 + slot * 3)
        rotation_rank = {template_id: index for index, template_id in enumerate(rotated)}

        def rank(template: dict) -> tuple:
            expected_total_km = template["distance"]["expected_total_m"] / 1000
            recent_penalty = 1 if template["id"] in recent_primary_ids[-6:] else 0
            scaling_penalty = 1 if expected_total_km > target_km + 1e-9 else 0
            phase_penalty = 0 if phase in template["phase_fit"] else 1
            return (
                preferred.index(template["dose_family"]) if template["dose_family"] in preferred else 99,
                phase_penalty,
                recent_penalty,
                scaling_penalty,
                rotation_rank[template["id"]],
                abs(template["distance"]["expected_structured_m"] - non_low_cap_m),
                abs(expected_total_km - target_km),
            )

        ranked = sorted((template for template in allowed if template["id"] not in used_candidate_ids), key=rank)
        chosen = ranked[:3]
        used_candidate_ids.update(template["id"] for template in chosen)
        slot_candidates = []
        for template in chosen:
            expected_total_km = template["distance"]["expected_total_m"] / 1000
            anchor = available_anchor(template, profile)
            slot_candidates.append(
                {
                    "template_id": template["id"],
                    "name": template["name"],
                    "dose_family": template["dose_family"],
                    "catalog_total_distance": round_distance(from_km(expected_total_km, unit)),
                    "catalog_non_low_distance": round_distance(
                        from_km(template["distance"]["expected_structured_m"] / 1000, unit)
                    ),
                    "catalog_quality_distance": round_distance(
                        from_km(template["distance"]["expected_quality_m"] / 1000, unit)
                    ),
                    "unit": unit,
                    "planned_total_distance": round_distance(from_km(target_km, unit)),
                    "non_low_proxy_cap": round_distance(from_km(non_low_cap_m / 1000, unit)),
                    "requires_scaling": (
                        abs(expected_total_km - target_km) > 0.051
                        or template["distance"]["expected_structured_m"] > non_low_cap_m
                    ),
                    "phase_fit": phase in template["phase_fit"],
                    "preferred_numeric_anchors": template.get("preferred_numeric_anchors", []),
                    "numeric_anchor_available": anchor,
                    "rpe_fallback": bool(template.get("rpe_fallback", False)),
                    "requires_familiarity_check": phase == "taper",
                    "comparable_history_available": bool(taper_familiar_history(profile)) if phase == "taper" else None,
                }
            )
        results.append(slot_candidates)
    return results


def dose_target(profile: dict, family: str | None, level: str, phase: str) -> dict | None:
    if family == "taper_sharpening":
        familiar = taper_familiar_history(profile)
        if not familiar:
            return {
                "target_minutes": None,
                "cap_minutes": None,
                "history_level": level,
                "rule": "do not select until a comparable familiar threshold/race-pace history check passes",
            }
        reference = statistics.median(float(item["work_minutes"]) for item in familiar[-4:])
        return {
            "target_minutes": round(reference * 0.50, 1),
            "cap_minutes": round(reference * 0.60, 1),
            "history_level": level,
            "rule": "taper familiar-work fraction",
        }
    if family not in DOSE_RANGES:
        return None
    low, high = DOSE_RANGES[family][level]
    successful = [float(item["work_minutes"]) for item in successful_history(profile, family)]
    reference = statistics.median(successful[-4:]) if successful else low
    reference = max(low, min(high, reference))
    cap = min(high, reference * 1.10 if successful else high)
    phase_factor = 0.60 if phase == "deload" else 1.0
    return {
        "target_minutes": round(min(cap, reference * phase_factor), 1),
        "cap_minutes": round(cap, 1),
        "history_level": level,
        "rule": "deload work fraction" if phase == "deload" else "current demonstrated family dose",
    }


def structured_long_candidates(
    catalog: dict,
    profile: dict,
    phase: str,
    level: str,
    target_km: float,
    l30_reference_km: float,
    non_low_allocation_m: int,
) -> list[dict]:
    if level == "novel":
        return []
    unit = profile["unit"]
    session_limit_km = min(to_km(profile["session_caps"]["long_run"], unit), l30_reference_km * 1.10)
    allowed = [
        template
        for template in catalog["templates"]
        if template["role"] == "structured_long_run"
        and template["selection_status"] == "active"
        and phase in template["phase_fit"]
        and profile["effort"] in template["effort_fit"]
        and template["distance"]["expected_total_m"] <= round(session_limit_km * 1000)
    ]
    ranked = sorted(
        allowed,
        key=lambda template: (
            abs(template["distance"]["expected_total_m"] / 1000 - target_km),
            template["distance"]["expected_structured_m"],
            template["id"],
        ),
    )
    return [
        {
            "template_id": template["id"],
            "name": template["name"],
            "catalog_total_distance": round_distance(
                from_km(template["distance"]["expected_total_m"] / 1000, unit)
            ),
            "catalog_non_low_distance": round_distance(
                from_km(template["distance"]["expected_structured_m"] / 1000, unit)
            ),
            "catalog_quality_distance": round_distance(
                from_km(template["distance"]["expected_quality_m"] / 1000, unit)
            ),
            "planned_total_distance": round_distance(from_km(target_km, unit)),
            "non_low_proxy_allocation": round_distance(from_km(non_low_allocation_m / 1000, unit)),
            "unit": unit,
            "requires_scaling": (
                abs(template["distance"]["expected_total_m"] / 1000 - target_km) > 0.051
                or template["distance"]["expected_structured_m"] > non_low_allocation_m
            ),
        }
        for template in ranked[:3]
    ]


def create_skeleton(profile: dict) -> dict:
    validate_profile(profile)
    catalog = load_json(CATALOG_PATH)
    base_hard_count, warnings = determine_hard_count(profile)
    phases, race_meta = create_phases(profile)
    level = experience_level(profile)
    unit = profile["unit"]
    initial_l30_km = to_km(profile["recent_training"]["longest_single_run_last_30_days"], unit)
    base_km = statistics.mean(to_km(value, unit) for value in profile["recent_training"]["last_4_weeks_distance"])
    stable_km = to_km(profile["stable_weekly_distance"], unit)
    initial_capacity_km = session_capacity_km(profile, base_hard_count, initial_l30_km)
    previous_build_km = min(base_km, stable_km * EFFORT_MULTIPLIER[profile["effort"]], initial_capacity_km)
    block_peak_km = previous_build_km
    last_phase: str | None = None
    prior_week_maxima_km: list[float] = []
    recent_primary_ids: list[str] = []
    structured_used_in_block = False
    eligible_weeks_in_block = 0
    taper_weeks = [week for week, phase in enumerate(phases, start=1) if phase == "taper"]
    weeks = []

    if race_meta["race_exists"] and race_meta["available_taper_weeks"] < race_meta["taper_weeks"]:
        warnings.append("The race occurs too early in the plan to provide the full preferred taper window.")
    if race_meta.get("race_week") and race_meta["race_week"] < 12:
        warnings.append(
            "Weeks after the race use conservative recovery assumptions; follow their predefined fallback before resuming hard work."
        )

    for week, phase in enumerate(phases, start=1):
        race_week = bool(race_meta["race_exists"] and week == race_meta["race_week"])
        include_long = not race_week
        current_hard_count = week_hard_count(profile, base_hard_count, phase, week, race_meta)
        l30_reference_km, l30_basis = rolling_l30_reference(initial_l30_km, prior_week_maxima_km, week)
        capacity_km = session_capacity_km(
            profile,
            current_hard_count,
            l30_reference_km,
            include_long=include_long,
            race_week=race_week,
        )

        if phase in {"deload", "taper"}:
            structured_used_in_block = False
            eligible_weeks_in_block = 0
        elif phase in {"build", "race_specific"}:
            eligible_weeks_in_block += 1
        structured_basic_eligible = (
            profile["effort"] == "hard"
            and int(profile["desired_runs_per_week"]) >= 5
            and base_hard_count >= 2
            and int(profile["recent_training"]["recent_hard_sessions_per_week"]) >= 2
            and level != "novel"
            and phase in {"build", "race_specific"}
            and eligible_weeks_in_block >= 3
            and not structured_used_in_block
            and not race_week
            and not profile["readiness"].get("historical_injury_without_current_symptoms", False)
            and not (
                race_meta.get("race_week")
                and race_meta["race_week"] < week <= race_meta["race_week"] + 4
            )
        )
        structured_limit_m = round(role_cap_km(profile, "long", l30_reference_km) * 1000)
        has_full_structured_template = any(
            template["role"] == "structured_long_run"
            and template["selection_status"] == "active"
            and phase in template["phase_fit"]
            and template["distance"]["expected_total_m"] <= structured_limit_m
            for template in catalog["templates"]
        )
        structured_intent = structured_basic_eligible and has_full_structured_template

        taper_position = taper_weeks.index(week) if phase == "taper" else None
        distance_km = progression_distance_km(
            profile,
            week=week,
            phase=phase,
            capacity_km=capacity_km,
            previous_build_km=previous_build_km,
            block_peak_km=block_peak_km,
            last_phase=last_phase,
            hold_for_structured_long=structured_intent,
            post_race_recovery=week == race_meta.get("post_race_recovery_week"),
            taper_position=taper_position,
            taper_count=len(taper_weeks),
        )

        roles = allocate_sessions_km(
            profile,
            distance_km,
            current_hard_count,
            l30_reference_km,
            phase=phase,
            include_long=include_long,
            race_week=race_week,
        )
        roles, displayed_week_distance = quantize_allocations(roles, distance_km, unit)
        hard_roles = [item for item in roles if item["role"] == "hard"]
        long_roles = [item for item in roles if item["role"] == "long"]
        conversational_roles = [item for item in roles if item["role"] == "conversational"]
        long_distance_km = long_roles[0]["distance_km"] if long_roles else 0.0

        non_low_cap = NON_LOW_CAP[profile["effort"]]
        non_low_budget_m = round(to_km(displayed_week_distance, unit) * non_low_cap * 1000)
        structured_non_low_allocation_m = 0
        if structured_intent and long_roles:
            structured_fraction = 0.20 if level == "adapted" else 0.30
            structured_non_low_allocation_m = min(
                round(long_distance_km * structured_fraction * 1000), non_low_budget_m
            )
        remaining_hard_non_low_m = max(0, non_low_budget_m - structured_non_low_allocation_m)
        hard_non_low_caps_m = []
        for index in range(len(hard_roles)):
            slot_cap = round(remaining_hard_non_low_m / max(1, len(hard_roles)))
            if structured_non_low_allocation_m and index == len(hard_roles) - 1:
                slot_cap = round(slot_cap * 0.75)
            hard_non_low_caps_m.append(slot_cap)

        candidates = shortlist_templates(
            catalog,
            profile,
            phase,
            level,
            week,
            [item["distance_km"] for item in hard_roles],
            hard_non_low_caps_m,
            l30_reference_km,
            recent_primary_ids,
        )
        hard_slots = []
        for index, (role, slot_candidates) in enumerate(zip(hard_roles, candidates)):
            family = slot_candidates[0]["dose_family"] if slot_candidates else None
            dose = dose_target(profile, family, level, phase)
            if (
                structured_non_low_allocation_m
                and index == len(hard_roles) - 1
                and dose
                and dose.get("target_minutes") is not None
            ):
                dose["target_minutes"] = round(dose["target_minutes"] * 0.75, 1)
                dose["cap_minutes"] = round(dose["cap_minutes"] * 0.75, 1)
                dose["structured_long_adjustment"] = "reduced 25% because a structured long run is planned"
            familiarity_supported = bool(taper_familiar_history(profile)) if phase == "taper" else True
            selected_id = slot_candidates[0]["template_id"] if slot_candidates and familiarity_supported else None
            if selected_id:
                recent_primary_ids.append(selected_id)
            elif slot_candidates and phase == "taper":
                warnings.append(
                    f"Week {week}: taper sharpening remains unselected until comparable familiar workout history is confirmed."
                )
            else:
                warnings.append(
                    f"Week {week}: no active {phase} template fits the hard-session and rolling-L30 caps; use a familiar time/RPE fallback or remove the slot."
                )
            hard_slots.append(
                {
                    "slot": index + 1,
                    "role": "taper_sharpening" if phase == "taper" else "hard_session",
                    "planned_total_distance": role["distance"],
                    "unit": unit,
                    "session_cap": role["cap"],
                    "rolling_l30_gate": round_distance(from_km(l30_reference_km * 1.10, unit)),
                    "non_low_proxy_cap": round_distance(from_km(hard_non_low_caps_m[index] / 1000, unit)),
                    "selected_template_id": selected_id,
                    "dose": dose,
                    "candidates": slot_candidates,
                    "fallback_if_not_selected": (
                        None
                        if selected_id
                        else (
                            "confirm and scale a familiar sharpening session within all caps"
                            if slot_candidates and phase == "taper"
                            else "replace with conversational running or a familiar time-based RPE session within all caps"
                        )
                    ),
                }
            )

        structured_candidates = []
        if structured_intent and long_roles:
            structured_candidates = structured_long_candidates(
                catalog,
                profile,
                phase,
                level,
                long_distance_km,
                l30_reference_km,
                structured_non_low_allocation_m,
            )
        structured_planned = bool(structured_candidates)
        if structured_planned:
            structured_used_in_block = True
        elif structured_intent:
            structured_non_low_allocation_m = 0

        maximum_planned_session_km = max((item["distance_km"] for item in roles), default=0.0)
        prior_week_maxima_km.append(maximum_planned_session_km)
        if week == race_meta.get("post_race_recovery_week"):
            # A post-race recovery week starts a new training block. Keeping the
            # pre-race peak here would make the ordinary post-deload exception
            # jump straight back to peak mileage in the following week.
            previous_build_km = distance_km
            block_peak_km = distance_km
        elif phase not in {"deload", "taper"}:
            previous_build_km = distance_km
            block_peak_km = max(block_peak_km, distance_km)
        last_phase = phase

        role_sum = round_distance(
            sum(slot["planned_total_distance"] for slot in hard_slots)
            + sum(item["distance"] for item in long_roles)
            + sum(item["distance"] for item in conversational_roles)
        )
        if abs(role_sum - displayed_week_distance) > 0.051:
            raise InputError(f"Week {week} distance closure failed after rounding")
        if any(item["distance"] == 0 for item in roles):
            warnings.append(
                f"Week {week}: at least one requested run rounds to zero; lower run frequency or generate a new complete plan with adjusted constraints."
            )

        long_run = {
            "scheduled": bool(long_roles),
            "target_distance": long_roles[0]["distance"] if long_roles else 0,
            "unit": unit,
            "pace": "conversational pace",
            "session_cap": long_roles[0]["cap"] if long_roles else round_distance(from_km(role_cap_km(profile, "long", l30_reference_km), unit)),
            "structured_eligible": structured_basic_eligible,
            "structured_planned": structured_planned,
            "selected_structured_template_id": structured_candidates[0]["template_id"] if structured_candidates else None,
            "structured_candidates": structured_candidates,
            "not_scheduled_reason": "formal race replaces the ordinary long run" if race_week else None,
        }
        week_data = {
            "week": week,
            "phase": phase,
            "assumes_normal_recovery": week > 1,
            "planned_training_distance": displayed_week_distance,
            "unit": unit,
            "scheduled_training_runs": len(roles),
            "hard_session_count": current_hard_count,
            "quality_stimulus_count_excluding_goal_race": current_hard_count + (1 if structured_planned else 0),
            "hard_slots": hard_slots,
            "long_run": long_run,
            "conversational_runs": {
                "count": len(conversational_roles),
                "distances": [item["distance"] for item in conversational_roles],
                "unit": unit,
                "pace": "conversational pace",
                "session_cap": round_distance(from_km(role_cap_km(profile, "conversational", l30_reference_km), unit)),
            },
            "non_low_proxy": {
                "method": "distance proxy; resolve exact minutes after paces are assigned",
                "cap_ratio": non_low_cap,
                "budget_distance": round_distance(from_km(non_low_budget_m / 1000, unit)),
                "hard_slot_caps": [round_distance(from_km(value / 1000, unit)) for value in hard_non_low_caps_m],
                "structured_long_allocation": round_distance(
                    from_km(structured_non_low_allocation_m / 1000, unit)
                ),
                "unit": unit,
            },
            "rolling_l30": {
                "reference_distance": round_distance(from_km(l30_reference_km, unit)),
                "single_session_gate": round_distance(from_km(l30_reference_km * 1.10, unit)),
                "unit": unit,
                "basis": l30_basis,
            },
            "distance_closure": {
                "hard_sessions": round_distance(sum(slot["planned_total_distance"] for slot in hard_slots)),
                "long_run": round_distance(sum(item["distance"] for item in long_roles)),
                "conversational_runs": round_distance(sum(item["distance"] for item in conversational_roles)),
                "sum": role_sum,
                "planned": displayed_week_distance,
                "difference": round_distance(role_sum - displayed_week_distance),
                "unit": unit,
            },
            "continuation_condition": "continue_only_with_normal_recovery" if week > 1 else None,
            "amber_fallback": "reduce quality work 10–20% or replace one hard session with conversational running",
        }
        if race_week:
            week_data["formal_race_separate"] = {
                "distance_km": race_meta["race_distance_km"],
                "distance": round_distance(from_km(race_meta["race_distance_km"], unit)),
                "unit": unit,
                "included_in_planned_training_distance": False,
                "replaces_ordinary_long_run": True,
            }
        weeks.append(week_data)

    stable_capacity_km = session_capacity_km(profile, base_hard_count, initial_l30_km)
    if stable_capacity_km + 1e-9 < stable_km:
        warnings.append(
            f"Current session and rolling-L30 caps can initially hold about {round_distance(from_km(stable_capacity_km, unit))} {unit}/week, below the stable target."
        )
    return {
        "schema_version": "running-plan-skeleton.v2",
        "status": "complete_12_week_skeleton",
        "plan_scope": {
            "week_count": 12,
            "full_12_week_plan_requested": True,
            "primary_goal": profile["planning_preferences"]["primary_goal"],
            "plan_start_date": profile["planning_preferences"]["plan_start_date"],
            "schedule_mode": profile["planning_preferences"]["schedule_mode"],
            "availability": profile["availability"],
        },
        "workout_library": {
            "selection_source": "bundled_workout_catalog",
            "schema_version": catalog["schema_version"],
            "template_count": catalog["template_count"],
        },
        "input_unit": unit,
        "experience_level": level,
        "hard_session_count": base_hard_count,
        "race": race_meta,
        "rules_applied": {
            "build_default_increase": 0.05,
            "build_absolute_increase_cap": 0.10,
            "weekly_ceiling_multiplier": EFFORT_MULTIPLIER[profile["effort"]],
            "non_low_cap": NON_LOW_CAP[profile["effort"]],
            "deload_distance_fraction": 0.65,
            "post_race_recovery_fraction": 0.50,
            "l30_single_session_multiplier": 1.10,
            "future_weeks_assume_normal_recovery": True,
        },
        "warnings": sorted(set(warnings)),
        "weeks": weeks,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Runtime athlete JSON outside the plugin repository")
    parser.add_argument("--output", type=Path, help="Optional output JSON path outside the plugin repository; stdout is used otherwise")
    return parser.parse_args()


def write_output_atomically(path: Path, rendered: str) -> None:
    parent = path.parent.resolve()
    if not parent.is_dir():
        raise InputError(f"Output directory does not exist: {parent}")
    temporary_name: str | None = None
    try:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(rendered)
        os.replace(temporary_name, path)
        temporary_name = None
    except OSError as exc:
        raise InputError(f"Could not write output file {path}: {exc}") from exc
    finally:
        if temporary_name:
            try:
                Path(temporary_name).unlink()
            except FileNotFoundError:
                pass


def main() -> int:
    args = parse_args()
    try:
        if is_inside_plugin_repo(args.input):
            raise InputError("Runtime athlete input must remain outside the entire plugin repository")
        if args.output and is_inside_plugin_repo(args.output):
            raise InputError("Generated athlete plans must remain outside the entire plugin repository")
        if args.output and args.output.resolve() == args.input.resolve():
            raise InputError("Output must not overwrite the runtime input")
        profile = load_json(args.input)
        result = create_skeleton(profile)
        rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output:
            write_output_atomically(args.output, rendered)
        else:
            sys.stdout.write(rendered)
    except InputError as exc:
        print(f"INPUT_ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
