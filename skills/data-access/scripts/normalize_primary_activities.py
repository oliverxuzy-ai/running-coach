#!/usr/bin/env python3
"""Normalize activities from one explicitly selected primary provider.

Provider adapters remain responsible for fetching data and normalizing units.
The CLI binds each run to the validated ``activity_primary`` in the workspace
provider state. This helper validates the normalized Garmin or Strava records,
repairs the two pinned MCP timestamp shapes, records field-level provenance,
and assigns stable canonical IDs. It deliberately does not compare providers,
deduplicate across providers, or maintain an activity index.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from validate_state import StateValidationError, validate_state


SUPPORTED_PROVIDERS = ("garmin", "strava")
ENVIRONMENTS = {"outdoor", "indoor", "unknown"}
CANONICAL_ID_NAMESPACE = uuid.UUID("879a4f6c-e68f-4f41-a60e-dbf834730d9f")
CANONICAL_FIELDS = (
    "sport_family",
    "sport_subtype",
    "environment",
    "start_utc",
    "start_local",
    "timezone",
    "elapsed_s",
    "moving_s",
    "distance_m",
    "avg_hr_bpm",
    "device",
)
ACTIVITY_CAPABILITIES = {
    "activity.summary",
    "activity.laps",
    "activity.streams.hr",
    "activity.streams.pace",
    "activity.streams.power",
    "activity.location",
    "activity.weather",
    "activity.gear",
}
INPUT_FIELDS = {
    "provider",
    "source_id",
    *CANONICAL_FIELDS,
    "capability_provenance",
}


class ActivityContractError(ValueError):
    """Raised when primary-provider activity input is unsafe or invalid."""


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _validate_primary(primary):
    if primary not in SUPPORTED_PROVIDERS:
        raise ActivityContractError("primary must be garmin or strava")
    return primary


def _parse_timestamp(value, field, *, utc=False):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ActivityContractError(f"{field} must be a non-empty ISO-8601 string or null")
    raw = value.strip()
    try:
        parsed = datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
    except ValueError as exc:
        raise ActivityContractError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ActivityContractError(f"{field} must include a timezone offset")
    if utc and parsed.utcoffset().total_seconds() != 0:
        parsed = parsed.astimezone(timezone.utc)
    return parsed


def _normalized_utc(value):
    parsed = _parse_timestamp(value, "start_utc", utc=True)
    if parsed is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _format_offset(offset):
    seconds = int(offset.total_seconds())
    sign = "+" if seconds >= 0 else "-"
    seconds = abs(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60
    return f"{sign}{hours:02d}:{minutes:02d}"


def _parse_normalized_timezone(value, field="timezone"):
    if not isinstance(value, str) or not value.strip():
        raise ActivityContractError(f"{field} must be a non-empty IANA timezone or offset")
    value = value.strip()
    offset_match = re.fullmatch(r"([+-])(\d{2}):(\d{2})", value)
    if offset_match:
        hours, minutes = int(offset_match.group(2)), int(offset_match.group(3))
        if hours > 14 or minutes > 59 or (hours == 14 and minutes != 0):
            raise ActivityContractError(f"{field} contains an invalid UTC offset")
        delta = timedelta(hours=hours, minutes=minutes)
        if offset_match.group(1) == "-":
            delta = -delta
        return timezone(delta), value
    try:
        return ZoneInfo(value), value
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ActivityContractError(
            f"{field} must be a normalized IANA timezone or numeric offset"
        ) from exc


def _validate_time_coherence(start_utc, start_local, timezone_name, label):
    utc_value = _parse_timestamp(start_utc, f"{label}.start_utc", utc=True)
    local_value = _parse_timestamp(start_local, f"{label}.start_local")
    if utc_value is not None and local_value is not None:
        delta = abs(
            (
                utc_value.astimezone(timezone.utc)
                - local_value.astimezone(timezone.utc)
            ).total_seconds()
        )
        if delta > 0.001:
            raise ActivityContractError(
                f"{label}.start_utc and start_local must represent the same instant"
            )
    if timezone_name is None:
        return
    zone, _ = _parse_normalized_timezone(timezone_name, f"{label}.timezone")
    if local_value is None:
        return
    # Round-trip the represented instant through the named zone. Checking only
    # possible offsets would incorrectly accept nonexistent spring-forward time.
    represented_utc = (
        utc_value.astimezone(timezone.utc)
        if utc_value is not None
        else local_value.astimezone(timezone.utc)
    )
    zoned_value = represented_utc.astimezone(zone)
    if (
        zoned_value.replace(tzinfo=None) != local_value.replace(tzinfo=None)
        or zoned_value.utcoffset() != local_value.utcoffset()
    ):
        raise ActivityContractError(
            f"{label}.start_local conflicts with the recorded timezone at that instant"
        )


def _parse_loose_provider_timestamp(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ActivityContractError(f"{field} must be a non-empty timestamp string")
    raw = value.strip()
    try:
        return datetime.fromisoformat(raw[:-1] + "+00:00" if raw.endswith("Z") else raw)
    except ValueError as exc:
        raise ActivityContractError(f"{field} must be a valid timestamp") from exc


def normalize_garmin_timestamps(start_time_gmt, start_time_local=None):
    """Normalize the pinned Garmin MCP's offsetless GMT/local timestamp pair."""
    gmt = _parse_loose_provider_timestamp(start_time_gmt, "start_time_gmt")
    if gmt.tzinfo is None:
        gmt = gmt.replace(tzinfo=timezone.utc)
    else:
        gmt = gmt.astimezone(timezone.utc)
    start_utc = gmt.isoformat().replace("+00:00", "Z")
    if start_time_local is None:
        return {"start_utc": start_utc, "start_local": None, "timezone": None}

    local = _parse_loose_provider_timestamp(start_time_local, "start_time_local")
    if local.tzinfo is None:
        wall_delta = local - gmt.replace(tzinfo=None)
        seconds = wall_delta.total_seconds()
        while seconds < -12 * 3600:
            seconds += 24 * 3600
        while seconds > 14 * 3600:
            seconds -= 24 * 3600
        if seconds < -12 * 3600 or seconds > 14 * 3600 or seconds % 60 != 0:
            raise ActivityContractError(
                "Garmin local/GMT timestamps do not imply a valid recorded UTC offset"
            )
        local = local.replace(tzinfo=timezone(timedelta(seconds=seconds)))
    if local.astimezone(timezone.utc) != gmt:
        raise ActivityContractError(
            "Garmin local/GMT timestamps do not represent the same instant"
        )
    offset_text = _format_offset(local.utcoffset())
    return {
        "start_utc": start_utc,
        "start_local": local.isoformat(),
        "timezone": offset_text,
    }


def _strava_timezone(value):
    if not isinstance(value, str) or not value.strip():
        raise ActivityContractError("Strava timezone must be a non-empty string")
    raw = value.strip()
    for candidate in reversed(raw.split()):
        if "/" in candidate:
            try:
                return ZoneInfo(candidate), candidate
            except (ZoneInfoNotFoundError, ValueError):
                pass
    offset_match = re.search(r"GMT([+-]\d{2}:\d{2})", raw)
    if offset_match:
        return _parse_normalized_timezone(offset_match.group(1), "Strava timezone")
    return _parse_normalized_timezone(raw, "Strava timezone")


def normalize_strava_timestamps(start_date, start_date_local, timezone_name):
    """Rebuild Strava's Z-suffixed local wall clock with its recorded zone."""
    start_utc_value = _parse_timestamp(start_date, "start_date", utc=True)
    if start_utc_value is None:
        raise ActivityContractError("start_date is required")
    raw_local = _parse_loose_provider_timestamp(start_date_local, "start_date_local")
    wall = raw_local.replace(tzinfo=None)
    zone, normalized_zone = _strava_timezone(timezone_name)
    candidates = [wall.replace(tzinfo=zone, fold=fold) for fold in (0, 1)]
    matches = [
        candidate
        for candidate in candidates
        if candidate.astimezone(timezone.utc) == start_utc_value.astimezone(timezone.utc)
    ]
    if not matches:
        raise ActivityContractError(
            "Strava UTC/local/timezone values do not represent the same instant"
        )
    local = matches[0]
    return {
        "start_utc": start_utc_value.astimezone(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        ),
        "start_local": local.isoformat(),
        "timezone": normalized_zone,
    }


def _validate_record(raw, position, primary):
    label = f"records[{position}]"
    if not isinstance(raw, dict):
        raise ActivityContractError(f"{label} must be an object")
    unknown = set(raw) - INPUT_FIELDS
    if unknown:
        raise ActivityContractError(f"{label} contains unsupported fields: {sorted(unknown)}")

    provider = raw.get("provider")
    if provider not in SUPPORTED_PROVIDERS:
        raise ActivityContractError(f"{label}.provider must be garmin or strava")
    if provider != primary:
        raise ActivityContractError(
            f"{label}.provider {provider!r} does not match selected activity primary {primary!r}"
        )

    raw = dict(raw)
    raw_start_utc = raw.get("start_utc")
    raw_start_local = raw.get("start_local")
    if provider == "garmin" and isinstance(raw_start_utc, str):
        utc_value = _parse_loose_provider_timestamp(raw_start_utc, f"{label}.start_utc")
        local_value = (
            _parse_loose_provider_timestamp(raw_start_local, f"{label}.start_local")
            if isinstance(raw_start_local, str)
            else None
        )
        if utc_value.tzinfo is None or (
            local_value is not None and local_value.tzinfo is None
        ):
            raw.update(normalize_garmin_timestamps(raw_start_utc, raw_start_local))
    elif (
        provider == "strava"
        and isinstance(raw_start_utc, str)
        and isinstance(raw_start_local, str)
        and raw_start_local.endswith("Z")
        and raw.get("timezone") is not None
    ):
        raw.update(
            normalize_strava_timestamps(
                raw_start_utc,
                raw_start_local,
                raw["timezone"],
            )
        )

    source_id = raw.get("source_id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise ActivityContractError(f"{label}.source_id must be a non-empty string")
    sport = raw.get("sport_family")
    if not isinstance(sport, str) or not sport.strip():
        raise ActivityContractError(f"{label}.sport_family must be a non-empty string")

    environment = raw.get("environment", "unknown")
    if environment not in ENVIRONMENTS:
        raise ActivityContractError(
            f"{label}.environment must be outdoor, indoor, or unknown"
        )

    start_utc = raw.get("start_utc")
    start_local = raw.get("start_local")
    _validate_time_coherence(start_utc, start_local, raw.get("timezone"), label)

    for field in ("sport_subtype", "timezone", "device"):
        value = raw.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ActivityContractError(f"{label}.{field} must be a non-empty string or null")

    for field in ("elapsed_s", "moving_s", "distance_m", "avg_hr_bpm"):
        value = raw.get(field)
        if value is not None and (not _is_number(value) or value < 0):
            raise ActivityContractError(
                f"{label}.{field} must be a finite non-negative number or null"
            )
    for field in ("elapsed_s", "moving_s", "avg_hr_bpm"):
        if raw.get(field) == 0:
            raise ActivityContractError(f"{label}.{field} must be positive when present")

    capability_provenance = raw.get("capability_provenance", {})
    if not isinstance(capability_provenance, dict):
        raise ActivityContractError(f"{label}.capability_provenance must be an object")
    for field, capability in capability_provenance.items():
        if field not in CANONICAL_FIELDS:
            raise ActivityContractError(
                f"{label}.capability_provenance contains unsupported field {field!r}"
            )
        if raw.get(field) is None:
            raise ActivityContractError(
                f"{label}.capability_provenance cannot describe a null field {field!r}"
            )
        if not isinstance(capability, str) or capability not in ACTIVITY_CAPABILITIES:
            raise ActivityContractError(
                f"{label}.capability_provenance.{field} is not an activity capability"
            )

    record = {field: raw.get(field) for field in INPUT_FIELDS}
    record.update(
        provider=provider,
        source_id=source_id.strip(),
        sport_family=sport.strip().lower(),
        environment=environment,
        capability_provenance=dict(capability_provenance),
    )
    if record["start_utc"] is not None:
        record["start_utc"] = _normalized_utc(record["start_utc"])
    return record


def _field_capability(source, field):
    explicit = source["capability_provenance"].get(field)
    if explicit is not None:
        return explicit
    if source["provider"] == "strava" and field in {
        "start_utc",
        "start_local",
        "elapsed_s",
        "moving_s",
    }:
        return "activity.laps"
    return "activity.summary"


def _canonical_id(provider, source_id):
    return str(uuid.uuid5(CANONICAL_ID_NAMESPACE, f"{provider}\0{source_id}"))


def _canonical_record(source):
    provider = source["provider"]
    record = {
        "canonical_id": _canonical_id(provider, source["source_id"]),
        "authority": provider,
        "authority_reason": "selected_activity_primary",
        "source_ids": {provider: source["source_id"]},
        "field_provenance": {},
        "field_capabilities": {},
    }
    for field in CANONICAL_FIELDS:
        value = source.get(field)
        record[field] = value
        if value is not None:
            record["field_provenance"][field] = provider
            record["field_capabilities"][field] = _field_capability(source, field)
    record["missing_fields"] = [field for field in CANONICAL_FIELDS if record[field] is None]
    return record


def normalize_primary_activities(records, primary):
    """Validate and normalize records from exactly one selected activity primary."""
    primary = _validate_primary(primary)
    if not isinstance(records, list):
        raise ActivityContractError("records must be an array")
    normalized = [_validate_record(record, i, primary) for i, record in enumerate(records)]
    identities = [(record["provider"], record["source_id"]) for record in normalized]
    if len(set(identities)) != len(identities):
        raise ActivityContractError("provider/source_id pairs must be unique")

    output_records = [_canonical_record(record) for record in normalized]
    output_records.sort(key=lambda record: (record.get("start_utc") or "", record["canonical_id"]))

    used = {}
    for record in output_records:
        for field, provider in record["field_provenance"].items():
            capability = record["field_capabilities"][field]
            source_id = record["source_ids"][provider]
            used.setdefault((provider, capability, source_id), set()).add(field)
    sources_used = [
        {
            "provider": provider,
            "capability": capability,
            "source_id": source_id,
            "fields": sorted(fields),
        }
        for (provider, capability, source_id), fields in sorted(used.items())
    ]
    return {
        "records": output_records,
        "sources_used": sources_used,
        "missing_capabilities": [],
        "ambiguous_matches": [],
        "provider_errors": [],
    }


def _read_input(path):
    try:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ActivityContractError("input JSON is invalid") from exc
    except (OSError, UnicodeError) as exc:
        raise ActivityContractError("input JSON file could not be read") from exc
    if isinstance(payload, dict):
        unknown = set(payload) - {"records"}
        if unknown:
            raise ActivityContractError(
                f"input envelope contains unsupported fields: {sorted(unknown)}"
            )
        if "records" not in payload:
            raise ActivityContractError("input envelope must contain records")
        return payload["records"]
    if isinstance(payload, list):
        return payload
    raise ActivityContractError("input JSON must be an array or an object containing records")


def _read_selected_primary(path):
    """Return the one currently usable activity primary from validated state."""
    try:
        with open(path, encoding="utf-8") as handle:
            state = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ActivityContractError("provider state JSON is invalid") from exc
    except (OSError, UnicodeError) as exc:
        raise ActivityContractError("provider state JSON file could not be read") from exc

    try:
        validate_state(state)
    except StateValidationError as exc:
        raise ActivityContractError(
            "provider state failed provider-contract validation"
        ) from exc

    primary = state["routing"]["activity_primary"]
    if primary is None:
        raise ActivityContractError("provider state has no selected activity primary")
    if state["routing"]["activity_discovery"] != [primary]:
        raise ActivityContractError(
            "selected activity primary is not currently usable"
        )
    return _validate_primary(primary)


def _atomic_write(path, value):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{destination.name}.", dir=str(destination.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _paths_alias(first, second):
    """Return true when two path spellings resolve to the same existing file."""
    try:
        if os.path.samefile(first, second):
            return True
    except OSError:
        pass
    return os.path.realpath(os.path.abspath(first)) == os.path.realpath(
        os.path.abspath(second)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON array or object containing a records array")
    parser.add_argument(
        "--state",
        required=True,
        help="validated athlete/data-sources.json that selects the activity primary",
    )
    parser.add_argument("--output", help="write the full result envelope atomically")
    args = parser.parse_args(argv)

    if args.output:
        if _paths_alias(args.output, args.input):
            parser.error("--output must not overwrite the input file")
        if _paths_alias(args.output, args.state):
            parser.error("--output must not overwrite the provider state file")

    try:
        primary = _read_selected_primary(args.state)
        records = _read_input(args.input)
        result = normalize_primary_activities(records, primary)
        if args.output:
            try:
                _atomic_write(args.output, result)
            except OSError as exc:
                raise ActivityContractError(
                    "output JSON file could not be written"
                ) from exc
        else:
            json.dump(result, sys.stdout, indent=2, sort_keys=True)
            sys.stdout.write("\n")
    except ActivityContractError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
