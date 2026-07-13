#!/usr/bin/env python3
"""Validate the non-secret provider routing state for an athlete workspace.

The validator deliberately knows only the shared provider contract. It does
not import an MCP SDK or inspect provider credentials, so it is safe to run in
either a Claude Code or Codex workspace.
"""

from __future__ import annotations

import argparse
import json
import ntpath
import os
import posixpath
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA_VERSION = 1
PROVIDERS = ("garmin", "strava", "whoop")
ACTIVITY_PROVIDERS = ("garmin", "strava")
RECOVERY_PROVIDERS = ("garmin", "whoop")
PROVIDER_STATES = frozenset(
    {"healthy", "unauthorized", "unavailable", "degraded", "not_selected"}
)
CAPABILITY_STATES = frozenset({"verified", "advertised", "missing", "error"})
CONCURRENCY_MODES = frozenset({"parallel", "serial"})
CAPABILITIES = (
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
)
_TOP_LEVEL_KEYS = frozenset({"schema_version", "probed_at", "providers", "routing"})
_PROVIDER_KEYS = frozenset({"state", "history_start", "concurrency", "capabilities"})
_ROUTING_KEYS = frozenset(
    {
        "enabled_providers",
        "activity_primary",
        "activity_discovery",
        "recovery_primary",
        "recovery_metric_definitions",
        "recovery_fallback",
    }
)

_FORBIDDEN_KEY_PARTS = frozenset(
    {
        "secret",
        "token",
        "password",
        "passwd",
        "api_key",
        "apikey",
        "credential",
        "credentials",
        "authorization",
        "cookie",
    }
)
_RAW_MCP_TOOL_RE = re.compile(r"mcp__[a-z0-9_-]+__[a-z0-9_-]+", re.IGNORECASE)
_CREDENTIAL_VALUE_RES = (
    re.compile(r"\b(?:bearer|basic)\s+\S+", re.IGNORECASE),
    re.compile(r"\b(?:sk|ghp|github_pat|xox[baprs])[-_][A-Za-z0-9_-]{8,}\b"),
    re.compile(
        r"\b[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"
    ),
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")


class StateValidationError(ValueError):
    """Raised when a provider state document violates the shared contract."""

    def __init__(self, errors: Sequence[str]):
        self.errors = tuple(errors)
        super().__init__("invalid data-sources state:\n- " + "\n- ".join(self.errors))


def _normalized_key_parts(key: str) -> set[str]:
    normalized = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
    parts = set(normalized.split("_"))
    parts.add(normalized)
    for width in (2, 3):
        words = normalized.split("_")
        parts.update("_".join(words[i : i + width]) for i in range(len(words) - width + 1))
    return parts


def _is_secret_key(key: str) -> bool:
    if _FORBIDDEN_KEY_PARTS & _normalized_key_parts(key):
        return True
    compact = re.sub(r"[^a-z0-9]+", "", key.lower())
    return any(
        compact == suffix or compact.endswith(suffix)
        for suffix in (
            "secret",
            "token",
            "password",
            "passwd",
            "apikey",
            "credential",
            "credentials",
            "authorization",
            "cookie",
        )
    )


def _looks_like_absolute_path(value: str) -> bool:
    return (
        value.startswith(("file://", "~/", "~\\"))
        or posixpath.isabs(value)
        or ntpath.isabs(value)
    )


def _scan_forbidden_values(value: Any, path: str, errors: list[str]) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}"
            if isinstance(key, str):
                if _is_secret_key(key):
                    errors.append(f"{child_path}: secret-bearing keys are not allowed")
                if _RAW_MCP_TOOL_RE.search(key):
                    errors.append(f"{child_path}: raw MCP tool names are not allowed")
                if _looks_like_absolute_path(key):
                    errors.append(f"{child_path}: absolute paths are not allowed")
            _scan_forbidden_values(child, child_path, errors)
        return

    if isinstance(value, list):
        for index, child in enumerate(value):
            _scan_forbidden_values(child, f"{path}[{index}]", errors)
        return

    if not isinstance(value, str):
        return

    if _RAW_MCP_TOOL_RE.search(value):
        errors.append(f"{path}: raw MCP tool names are not allowed")
    if _looks_like_absolute_path(value):
        errors.append(f"{path}: absolute paths are not allowed")
    if any(pattern.search(value) for pattern in _CREDENTIAL_VALUE_RES):
        errors.append(f"{path}: credential-like values are not allowed")


def _check_keys(
    value: Mapping[str, Any], expected: Iterable[str], path: str, errors: list[str]
) -> None:
    expected_set = set(expected)
    actual_set = set(value)
    for missing in sorted(expected_set - actual_set):
        errors.append(f"{path}.{missing}: required field is missing")
    for extra in sorted(actual_set - expected_set):
        errors.append(f"{path}.{extra}: unknown field")


def _check_enum(value: Any, allowed: frozenset[str], path: str, errors: list[str]) -> None:
    if not isinstance(value, str) or value not in allowed:
        errors.append(f"{path}: expected one of {', '.join(sorted(allowed))}")


def _validate_probed_at(value: Any, errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, str) or not _TIMESTAMP_RE.match(value):
        errors.append("$.probed_at: expected null or an ISO-8601 timestamp with timezone")
        return
    candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        errors.append("$.probed_at: expected null or an ISO-8601 timestamp with timezone")
        return
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        errors.append("$.probed_at: timestamp must include a UTC offset or Z")


def _validate_history_start(value: Any, path: str, errors: list[str]) -> None:
    if value is None:
        return
    if not isinstance(value, str) or not _DATE_RE.match(value):
        errors.append(f"{path}: expected null or a YYYY-MM-DD date")
        return
    try:
        date.fromisoformat(value)
    except ValueError:
        errors.append(f"{path}: expected null or a valid YYYY-MM-DD date")


def _validate_provider_list(value: Any, path: str, errors: list[str]) -> list[str]:
    if not isinstance(value, list):
        errors.append(f"{path}: expected an array of provider names")
        return []

    valid: list[str] = []
    seen: set[str] = set()
    for index, provider in enumerate(value):
        item_path = f"{path}[{index}]"
        if not isinstance(provider, str) or provider not in PROVIDERS:
            errors.append(f"{item_path}: expected one of {', '.join(PROVIDERS)}")
            continue
        if provider in seen:
            errors.append(f"{item_path}: duplicate provider {provider!r}")
            continue
        seen.add(provider)
        valid.append(provider)
    return valid


def _activity_provider_is_usable(document: Mapping[str, Any], provider: str) -> bool:
    provider_state = document["providers"][provider]
    return (
        provider in document["routing"]["enabled_providers"]
        and provider_state["state"] in {"healthy", "degraded"}
        and provider_state["capabilities"]["activity.list"] == "verified"
    )


def _recovery_provider_is_usable(document: Mapping[str, Any], provider: str) -> bool:
    provider_state = document["providers"][provider]
    return (
        provider in document["routing"]["enabled_providers"]
        and provider_state["state"] in {"healthy", "degraded"}
        and any(
            provider_state["capabilities"][capability] == "verified"
            for capability in ("recovery.rhr", "recovery.hrv", "recovery.sleep")
        )
    )


def validate_state(document: Any) -> None:
    """Validate a decoded ``athlete/data-sources.json`` document.

    ``None`` is returned on success. All independently detectable errors are
    collected into one :class:`StateValidationError` on failure.
    """

    errors: list[str] = []
    _scan_forbidden_values(document, "$", errors)

    if not isinstance(document, Mapping):
        errors.append("$: expected a JSON object")
        raise StateValidationError(errors)

    _check_keys(document, _TOP_LEVEL_KEYS, "$", errors)

    schema_version = document.get("schema_version")
    if type(schema_version) is not int or schema_version != SCHEMA_VERSION:
        errors.append(f"$.schema_version: expected integer {SCHEMA_VERSION}")

    probed_at = document.get("probed_at")
    _validate_probed_at(probed_at, errors)

    providers = document.get("providers")
    if not isinstance(providers, Mapping):
        errors.append("$.providers: expected an object")
        providers = {}
    else:
        _check_keys(providers, PROVIDERS, "$.providers", errors)

    for provider in PROVIDERS:
        provider_state = providers.get(provider)
        provider_path = f"$.providers.{provider}"
        if not isinstance(provider_state, Mapping):
            if provider in providers:
                errors.append(f"{provider_path}: expected an object")
            continue

        _check_keys(provider_state, _PROVIDER_KEYS, provider_path, errors)
        _check_enum(
            provider_state.get("state"),
            PROVIDER_STATES,
            f"{provider_path}.state",
            errors,
        )
        _validate_history_start(
            provider_state.get("history_start"),
            f"{provider_path}.history_start",
            errors,
        )
        _check_enum(
            provider_state.get("concurrency"),
            CONCURRENCY_MODES,
            f"{provider_path}.concurrency",
            errors,
        )

        capabilities = provider_state.get("capabilities")
        if not isinstance(capabilities, Mapping):
            errors.append(f"{provider_path}.capabilities: expected an object")
            continue
        _check_keys(capabilities, CAPABILITIES, f"{provider_path}.capabilities", errors)
        for capability in CAPABILITIES:
            if capability in capabilities:
                _check_enum(
                    capabilities[capability],
                    CAPABILITY_STATES,
                    f"{provider_path}.capabilities.{capability}",
                    errors,
                )

    routing = document.get("routing")
    if not isinstance(routing, Mapping):
        errors.append("$.routing: expected an object")
        routing = {}
    else:
        _check_keys(routing, _ROUTING_KEYS, "$.routing", errors)

    enabled = _validate_provider_list(
        routing.get("enabled_providers"), "$.routing.enabled_providers", errors
    )
    enabled_set = set(enabled)
    discovery = _validate_provider_list(
        routing.get("activity_discovery"), "$.routing.activity_discovery", errors
    )

    activity_primary = routing.get("activity_primary")
    valid_activity_primary = (
        activity_primary
        if isinstance(activity_primary, str) and activity_primary in ACTIVITY_PROVIDERS
        else None
    )
    usable_activity_providers = []
    for provider in ACTIVITY_PROVIDERS:
        provider_state = providers.get(provider)
        provider_capabilities = (
            provider_state.get("capabilities")
            if isinstance(provider_state, Mapping)
            else None
        )
        if (
            provider in enabled_set
            and isinstance(provider_state, Mapping)
            and provider_state.get("state") in {"healthy", "degraded"}
            and isinstance(provider_capabilities, Mapping)
            and provider_capabilities.get("activity.list") == "verified"
        ):
            usable_activity_providers.append(provider)
    if activity_primary is not None and valid_activity_primary is None:
        errors.append(
            "$.routing.activity_primary: expected null or one of "
            f"{', '.join(ACTIVITY_PROVIDERS)}"
        )
    elif valid_activity_primary is None:
        if probed_at is not None and usable_activity_providers:
            errors.append(
                "$.routing.activity_primary: required after probing when an enabled "
                "activity provider is usable"
            )
        if discovery:
            errors.append(
                "$.routing.activity_discovery: must be [] when activity_primary is null"
            )
    else:
        if valid_activity_primary not in enabled_set:
            errors.append(
                "$.routing.activity_primary: selected provider must also appear in "
                "enabled_providers"
            )
        primary_state = providers.get(valid_activity_primary)
        primary_capabilities = (
            primary_state.get("capabilities")
            if isinstance(primary_state, Mapping)
            else None
        )
        primary_is_usable = (
            valid_activity_primary in enabled_set
            and isinstance(primary_state, Mapping)
            and primary_state.get("state") in {"healthy", "degraded"}
            and isinstance(primary_capabilities, Mapping)
            and primary_capabilities.get("activity.list") == "verified"
        )
        expected_discovery = [valid_activity_primary] if primary_is_usable else []
        if discovery != expected_discovery:
            availability = "usable" if primary_is_usable else "not usable"
            errors.append(
                "$.routing.activity_discovery: must equal "
                f"{expected_discovery!r} while activity_primary is {availability}"
            )

    for provider in PROVIDERS:
        provider_state = providers.get(provider)
        if not isinstance(provider_state, Mapping):
            continue
        if (
            probed_at is not None
            and provider not in enabled_set
            and provider_state.get("state") != "not_selected"
        ):
            errors.append(
                f"$.providers.{provider}.state: a provider outside enabled_providers "
                "must be not_selected after onboarding"
            )
        if provider_state.get("state") != "not_selected":
            continue
        if provider in enabled_set:
            errors.append(
                f"$.providers.{provider}.state: not_selected provider cannot appear in "
                "enabled_providers"
            )
        if provider in discovery:
            errors.append(
                f"$.providers.{provider}.state: not_selected provider cannot appear in "
                "activity_discovery"
            )
        capabilities = provider_state.get("capabilities")
        if isinstance(capabilities, Mapping):
            non_missing = sorted(
                capability
                for capability, state in capabilities.items()
                if capability in CAPABILITIES and state != "missing"
            )
            if non_missing:
                errors.append(
                    f"$.providers.{provider}.capabilities: not_selected requires all "
                    f"capabilities to be missing (found {', '.join(non_missing)})"
                )

    recovery_primary = routing.get("recovery_primary")
    recovery_primary_is_usable = False
    valid_recovery_primary = (
        recovery_primary
        if isinstance(recovery_primary, str) and recovery_primary in RECOVERY_PROVIDERS
        else None
    )
    if recovery_primary is not None and valid_recovery_primary is None:
        errors.append(
            "$.routing.recovery_primary: expected null or one of "
            f"{', '.join(RECOVERY_PROVIDERS)}"
        )
    elif valid_recovery_primary is not None:
        if valid_recovery_primary not in enabled_set:
            errors.append(
                "$.routing.recovery_primary: selected provider must also appear in "
                "enabled_providers"
            )
        primary_state = providers.get(valid_recovery_primary)
        primary_capabilities = (
            primary_state.get("capabilities")
            if isinstance(primary_state, Mapping)
            else None
        )
        recovery_primary_is_usable = (
            valid_recovery_primary in enabled_set
            and isinstance(primary_state, Mapping)
            and primary_state.get("state") in {"healthy", "degraded"}
            and isinstance(primary_capabilities, Mapping)
            and any(
                primary_capabilities.get(capability) == "verified"
                for capability in ("recovery.rhr", "recovery.hrv", "recovery.sleep")
            )
        )

    recovery_definitions = routing.get("recovery_metric_definitions")
    definition_keys = {"rhr", "hrv", "sleep"}
    if not isinstance(recovery_definitions, Mapping):
        errors.append("$.routing.recovery_metric_definitions: expected an object")
        recovery_definitions = {}
    else:
        _check_keys(
            recovery_definitions,
            definition_keys,
            "$.routing.recovery_metric_definitions",
            errors,
        )
    primary_capabilities = None
    if valid_recovery_primary is not None:
        primary_state = providers.get(valid_recovery_primary)
        if isinstance(primary_state, Mapping):
            primary_capabilities = primary_state.get("capabilities")
    for metric in sorted(definition_keys):
        definition = recovery_definitions.get(metric)
        path = f"$.routing.recovery_metric_definitions.{metric}"
        if definition is not None and (
            not isinstance(definition, str) or not definition.strip()
        ):
            errors.append(f"{path}: expected a non-empty string or null")
            continue
        capability = f"recovery.{metric}"
        verified = (
            isinstance(primary_capabilities, Mapping)
            and primary_capabilities.get(capability) == "verified"
        )
        if recovery_primary is None and definition is not None:
            errors.append(f"{path}: must be null without a recovery_primary")
        elif recovery_primary_is_usable and verified and definition is None:
            errors.append(f"{path}: required when {capability} is verified")
        elif recovery_primary_is_usable and not verified and definition is not None:
            errors.append(f"{path}: must be null until {capability} is verified")

    if routing.get("recovery_fallback") is not None:
        errors.append("$.routing.recovery_fallback: must be null; recovery cannot be spliced")

    if enabled and probed_at is None:
        errors.append("$.probed_at: required after one or more providers are enabled")

    if errors:
        raise StateValidationError(errors)


def validate_transition(
    previous: Any,
    current: Any,
    *,
    allow_activity_primary_change: bool = False,
    allow_recovery_primary_change: bool = False,
) -> None:
    """Validate a later state against the last accepted workspace state.

    Primary changes are rejected by default. The caller may authorize one only
    after recording an explicit user choice. A newly selected non-null primary
    must already be usable; outage retention is represented by an unchanged
    primary with degraded capabilities.
    """

    validate_state(previous)
    validate_state(current)
    previous_routing = previous["routing"]
    current_routing = current["routing"]
    errors: list[str] = []

    previous_activity = previous_routing["activity_primary"]
    current_activity = current_routing["activity_primary"]
    if previous_activity != current_activity:
        if not allow_activity_primary_change:
            errors.append(
                "$.routing.activity_primary: changed without explicit user authorization"
            )
        elif current_activity is not None and not _activity_provider_is_usable(
            current, current_activity
        ):
            errors.append(
                "$.routing.activity_primary: a newly selected provider must be usable"
            )

    previous_recovery = previous_routing["recovery_primary"]
    current_recovery = current_routing["recovery_primary"]
    if previous_recovery != current_recovery:
        if not allow_recovery_primary_change:
            errors.append(
                "$.routing.recovery_primary: changed without explicit user authorization"
            )
        elif current_recovery is not None and not _recovery_provider_is_usable(
            current, current_recovery
        ):
            errors.append(
                "$.routing.recovery_primary: a newly selected provider must be usable"
            )
    elif (
        current_recovery is not None
        and not _recovery_provider_is_usable(current, current_recovery)
        and previous_routing["recovery_metric_definitions"]
        != current_routing["recovery_metric_definitions"]
    ):
        errors.append(
            "$.routing.recovery_metric_definitions: must remain unchanged while the "
            "retained recovery primary is unusable"
        )

    if errors:
        raise StateValidationError(errors)


def _load_file(path: Path | str) -> Any:
    state_path = Path(path)
    try:
        document = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StateValidationError(
            (f"invalid JSON at line {exc.lineno}, column {exc.colno}",)
        ) from exc
    except (OSError, UnicodeError) as exc:
        raise StateValidationError(("state JSON file could not be read",)) from exc
    return document


def validate_file(path: Path | str) -> None:
    """Load and validate a state file."""

    document = _load_file(path)
    validate_state(document)


def _paths_alias(first: Path | str, second: Path | str) -> bool:
    """Return true when two path spellings resolve to the same existing file."""
    try:
        if os.path.samefile(first, second):
            return True
    except OSError:
        pass
    return os.path.realpath(os.path.abspath(first)) == os.path.realpath(
        os.path.abspath(second)
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate athlete/data-sources.json against the provider contract."
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="athlete/data-sources.json",
        help="state file to validate (default: athlete/data-sources.json)",
    )
    parser.add_argument(
        "--previous",
        help="last accepted state; enables transition validation for an update candidate",
    )
    parser.add_argument(
        "--allow-activity-primary-change",
        action="store_true",
        help="authorize a primary change after an explicit user activity-source choice",
    )
    parser.add_argument(
        "--allow-recovery-primary-change",
        action="store_true",
        help="authorize a primary change after an explicit user recovery-source choice",
    )
    args = parser.parse_args(argv)

    if (
        args.allow_activity_primary_change or args.allow_recovery_primary_change
    ) and not args.previous:
        parser.error("primary-change authorization requires --previous")
    if args.previous and _paths_alias(args.path, args.previous):
        parser.error("candidate and previous state must be separate files")

    try:
        if args.previous:
            previous = _load_file(args.previous)
            current = _load_file(args.path)
            validate_transition(
                previous,
                current,
                allow_activity_primary_change=args.allow_activity_primary_change,
                allow_recovery_primary_change=args.allow_recovery_primary_change,
            )
        else:
            validate_file(args.path)
    except StateValidationError as exc:
        print(exc, file=sys.stderr)
        return 1
    print("valid data-sources state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
