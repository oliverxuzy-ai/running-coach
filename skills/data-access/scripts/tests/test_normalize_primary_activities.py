import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPT_DIR)

from normalize_primary_activities import (  # noqa: E402
    CANONICAL_ID_NAMESPACE,
    ActivityContractError,
    main,
    normalize_garmin_timestamps,
    normalize_primary_activities,
    normalize_strava_timestamps,
)


BASE_START = datetime(2026, 7, 13, 14, 0, tzinfo=timezone.utc)
REPO_ROOT = Path(__file__).resolve().parents[4]
STATE_TEMPLATE = (
    REPO_ROOT / "skills" / "coach-init" / "templates" / "data-sources-template.json"
)


def selected_state(primary, *, usable=True):
    state = json.loads(STATE_TEMPLATE.read_text(encoding="utf-8"))
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    for provider_state in state["providers"].values():
        provider_state["state"] = "not_selected"
    if primary is not None:
        state["routing"]["enabled_providers"] = [primary]
        state["routing"]["activity_primary"] = primary
        state["providers"][primary]["state"] = "healthy" if usable else "unauthorized"
        if usable:
            state["providers"][primary]["capabilities"]["activity.list"] = "verified"
            state["routing"]["activity_discovery"] = [primary]
    return state


def write_selected_state(tmp_path, primary, *, usable=True):
    path = tmp_path / "data-sources.json"
    path.write_text(
        json.dumps(selected_state(primary, usable=usable)),
        encoding="utf-8",
    )
    return path


def activity(provider, source_id, **overrides):
    start = overrides.pop("start", BASE_START)
    record = {
        "provider": provider,
        "source_id": source_id,
        "sport_family": "running",
        "sport_subtype": "road_running",
        "environment": "outdoor",
        "start_utc": start.isoformat().replace("+00:00", "Z"),
        "start_local": start.astimezone(timezone(timedelta(hours=-7))).isoformat(),
        "timezone": "-07:00",
        "elapsed_s": 3600,
        "moving_s": 3500,
        "distance_m": 10000,
        "avg_hr_bpm": 150,
        "device": None,
    }
    record.update(overrides)
    return record


def test_primary_record_has_stable_uuid_authority_and_provenance():
    result = normalize_primary_activities(
        [activity("garmin", "g-1", device="Forerunner")], "garmin"
    )

    assert len(result["records"]) == 1
    record = result["records"][0]
    assert record["canonical_id"] == str(
        uuid.uuid5(CANONICAL_ID_NAMESPACE, "garmin\0g-1")
    )
    assert record["authority"] == "garmin"
    assert record["authority_reason"] == "selected_activity_primary"
    assert record["source_ids"] == {"garmin": "g-1"}
    assert set(record["field_provenance"].values()) == {"garmin"}
    assert record["field_capabilities"]["distance_m"] == "activity.summary"
    assert "device" not in record["missing_fields"]


def test_ids_are_stable_across_runs_and_input_order():
    first = normalize_primary_activities(
        [
            activity("garmin", "later", start=BASE_START + timedelta(hours=1)),
            activity("garmin", "earlier"),
        ],
        "garmin",
    )
    second = normalize_primary_activities(
        [activity("garmin", "earlier"), activity("garmin", "later", start=BASE_START + timedelta(hours=1))],
        "garmin",
    )
    assert [record["canonical_id"] for record in first["records"]] == [
        record["canonical_id"] for record in second["records"]
    ]
    assert [record["source_ids"]["garmin"] for record in first["records"]] == [
        "earlier",
        "later",
    ]


def test_same_source_id_in_different_provider_namespaces_has_different_id():
    garmin_id = normalize_primary_activities([activity("garmin", "same")], "garmin")[
        "records"
    ][0]["canonical_id"]
    strava_id = normalize_primary_activities([activity("strava", "same")], "strava")[
        "records"
    ][0]["canonical_id"]
    assert garmin_id != strava_id


def test_strava_timing_capabilities_are_preserved_in_envelope():
    result = normalize_primary_activities([activity("strava", "s")], "strava")
    record = result["records"][0]
    assert record["field_capabilities"]["start_utc"] == "activity.laps"
    assert record["field_capabilities"]["elapsed_s"] == "activity.laps"
    assert record["field_capabilities"]["timezone"] == "activity.summary"

    lap_source = next(
        item for item in result["sources_used"] if item["capability"] == "activity.laps"
    )
    assert lap_source["provider"] == "strava"
    assert set(lap_source["fields"]) == {
        "elapsed_s",
        "moving_s",
        "start_local",
        "start_utc",
    }


def test_explicit_capability_provenance_reaches_sources_used():
    result = normalize_primary_activities(
        [
            activity(
                "garmin",
                "g",
                capability_provenance={"avg_hr_bpm": "activity.streams.hr"},
            )
        ],
        "garmin",
    )
    stream_source = next(
        item
        for item in result["sources_used"]
        if item["capability"] == "activity.streams.hr"
    )
    assert stream_source["fields"] == ["avg_hr_bpm"]


def test_result_has_no_index_or_cross_provider_matching_output():
    result = normalize_primary_activities([activity("garmin", "g")], "garmin")
    assert "activity_index" not in result
    assert result["ambiguous_matches"] == []
    assert result["missing_capabilities"] == []
    assert result["provider_errors"] == []


def test_duplicate_provider_source_id_fails_closed():
    with pytest.raises(ActivityContractError, match="provider/source_id pairs"):
        normalize_primary_activities(
            [activity("garmin", "g"), activity("garmin", "g")], "garmin"
        )


def test_provider_mismatch_fails_closed():
    with pytest.raises(ActivityContractError, match="does not match selected activity primary"):
        normalize_primary_activities([activity("strava", "s")], "garmin")


def test_mixed_provider_input_fails_closed():
    with pytest.raises(ActivityContractError, match=r"records\[1\].*activity primary"):
        normalize_primary_activities(
            [activity("garmin", "g"), activity("strava", "s")], "garmin"
        )


@pytest.mark.parametrize("primary", [None, "whoop", "GARMIN", True])
def test_invalid_primary_fails_closed(primary):
    with pytest.raises(ActivityContractError, match="primary must be garmin or strava"):
        normalize_primary_activities([], primary)


def test_unknown_record_fields_and_non_array_input_fail_closed():
    with pytest.raises(ActivityContractError, match="unsupported fields"):
        normalize_primary_activities(
            [{**activity("garmin", "g"), "surprise": 1}], "garmin"
        )
    with pytest.raises(ActivityContractError, match="records must be an array"):
        normalize_primary_activities({"records": []}, "garmin")


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"elapsed_s": True}, "finite non-negative"),
        ({"avg_hr_bpm": 0}, "positive when present"),
        ({"device": []}, "device"),
        ({"capability_provenance": []}, "must be an object"),
    ],
)
def test_strict_input_types_fail_closed(overrides, message):
    with pytest.raises(ActivityContractError, match=message):
        normalize_primary_activities([activity("garmin", "g", **overrides)], "garmin")


def test_invalid_capability_provenance_fails_closed():
    with pytest.raises(ActivityContractError, match="activity capability"):
        normalize_primary_activities(
            [
                activity(
                    "garmin",
                    "g",
                    capability_provenance={"avg_hr_bpm": "recovery.rhr"},
                )
            ],
            "garmin",
        )
    with pytest.raises(ActivityContractError, match="cannot describe a null field"):
        normalize_primary_activities(
            [
                activity(
                    "garmin",
                    "g",
                    device=None,
                    capability_provenance={"device": "activity.gear"},
                )
            ],
            "garmin",
        )


@pytest.mark.parametrize("legacy_field", ["origin_ids", "garmin_native"])
def test_legacy_cross_provider_fields_are_rejected(legacy_field):
    with pytest.raises(ActivityContractError, match="unsupported fields"):
        normalize_primary_activities(
            [{**activity("garmin", "g"), legacy_field: []}],
            "garmin",
        )


def test_input_rejects_utc_local_timestamp_mismatch():
    with pytest.raises(ActivityContractError, match="same instant"):
        normalize_primary_activities(
            [activity("garmin", "g", start_local="2026-07-13T07:01:40-07:00")],
            "garmin",
        )


def test_input_rejects_nonexistent_dst_spring_forward_local_time():
    with pytest.raises(ActivityContractError, match="recorded timezone at that instant"):
        normalize_primary_activities(
            [
                activity(
                    "strava",
                    "s",
                    start_utc="2024-03-10T07:30:00Z",
                    start_local="2024-03-10T02:30:00-05:00",
                    timezone="America/New_York",
                )
            ],
            "strava",
        )


@pytest.mark.parametrize(
    ("gmt", "local", "expected_offset"),
    [
        ("2024-01-15 15:00:00", "2024-01-15 07:00:00", "-08:00"),
        ("2024-07-15 14:00:00", "2024-07-15 07:00:00", "-07:00"),
    ],
)
def test_pinned_garmin_offsetless_timestamp_fixture_normalizes(
    gmt, local, expected_offset
):
    normalized = normalize_garmin_timestamps(gmt, local)
    assert normalized["timezone"] == expected_offset
    record = activity("garmin", "g", **normalized)
    result = normalize_primary_activities([record], "garmin")
    assert result["records"][0]["start_local"].endswith(expected_offset)


def test_normalizer_directly_accepts_pinned_garmin_timestamp_shape():
    result = normalize_primary_activities(
        [
            activity(
                "garmin",
                "g",
                start_utc="2024-01-15 15:00:00",
                start_local="2024-01-15 07:00:00",
                timezone=None,
            )
        ],
        "garmin",
    )
    record = result["records"][0]
    assert record["start_utc"] == "2024-01-15T15:00:00Z"
    assert record["start_local"] == "2024-01-15T07:00:00-08:00"


@pytest.mark.parametrize(
    ("utc_value", "local_wall", "expected_offset"),
    [
        ("2024-01-15T15:00:00Z", "2024-01-15T10:00:00Z", "-05:00"),
        ("2024-07-15T14:00:00Z", "2024-07-15T10:00:00Z", "-04:00"),
        ("2024-11-03T06:30:00Z", "2024-11-03T01:30:00Z", "-05:00"),
    ],
)
def test_pinned_strava_z_local_fixture_reconstructs_dst_offset(
    utc_value, local_wall, expected_offset
):
    normalized = normalize_strava_timestamps(
        utc_value,
        local_wall,
        "(GMT-05:00) America/New_York",
    )
    assert normalized["timezone"] == "America/New_York"
    assert normalized["start_local"].endswith(expected_offset)
    normalize_primary_activities(
        [activity("strava", "s", **normalized)],
        "strava",
    )


def test_normalizer_directly_accepts_pinned_strava_timestamp_shape():
    result = normalize_primary_activities(
        [
            activity(
                "strava",
                "s",
                start_utc="2024-07-15T14:00:00Z",
                start_local="2024-07-15T10:00:00Z",
                timezone="(GMT-05:00) America/New_York",
            )
        ],
        "strava",
    )
    record = result["records"][0]
    assert record["start_local"] == "2024-07-15T10:00:00-04:00"
    assert record["timezone"] == "America/New_York"


def test_invalid_timezone_and_malformed_strava_zone_fail_closed():
    with pytest.raises(ActivityContractError, match="normalized IANA timezone"):
        normalize_primary_activities(
            [activity("garmin", "g", timezone="../etc/passwd")], "garmin"
        )
    with pytest.raises(ActivityContractError, match="normalized IANA timezone"):
        normalize_strava_timestamps(
            "2024-01-15T15:00:00Z",
            "2024-01-15T07:00:00Z",
            "../etc/passwd",
        )


def test_cli_atomically_writes_result_without_index(tmp_path):
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "nested" / "result.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(
        json.dumps({"records": [activity("garmin", "g")]}),
        encoding="utf-8",
    )

    assert main(
        [str(input_path), "--state", str(state_path), "--output", str(output_path)]
    ) == 0
    result = json.loads(output_path.read_text(encoding="utf-8"))
    assert len(result["records"]) == 1
    assert "activity_index" not in result
    assert not list(output_path.parent.glob(".result.json.*"))


def test_cli_prints_result_for_array_input(tmp_path, capsys):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "strava")
    input_path.write_text(json.dumps([activity("strava", "s")]), encoding="utf-8")
    assert main([str(input_path), "--state", str(state_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["records"][0]["authority"] == "strava"


def test_cli_rejects_output_overwriting_input_without_mutation(tmp_path):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(
        json.dumps({"records": [activity("garmin", "g")]}),
        encoding="utf-8",
    )
    before = input_path.read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        main(
            [
                str(input_path),
                "--state",
                str(state_path),
                "--output",
                str(input_path),
            ]
        )
    assert input_path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"records": [], "activity_index": {}},
        "records",
        None,
    ],
)
def test_cli_rejects_invalid_or_unknown_input_envelope(tmp_path, payload):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    assert main([str(input_path), "--state", str(state_path)]) == 2


def test_cli_rejects_provider_mismatch_and_missing_file(tmp_path):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(
        json.dumps({"records": [activity("strava", "s")]}),
        encoding="utf-8",
    )
    assert main([str(input_path), "--state", str(state_path)]) == 2
    assert main([str(tmp_path / "missing.json"), "--state", str(state_path)]) == 2


def test_cli_rejects_state_without_a_usable_selected_primary(tmp_path):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps([activity("garmin", "g")]), encoding="utf-8")

    no_primary = write_selected_state(tmp_path, None)
    assert main([str(input_path), "--state", str(no_primary)]) == 2

    unavailable = write_selected_state(tmp_path, "garmin", usable=False)
    assert main([str(input_path), "--state", str(unavailable)]) == 2


def test_cli_rejects_output_overwriting_provider_state(tmp_path):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(json.dumps([activity("garmin", "g")]), encoding="utf-8")
    before = state_path.read_text(encoding="utf-8")

    with pytest.raises(SystemExit, match="2"):
        main(
            [
                str(input_path),
                "--state",
                str(state_path),
                "--output",
                str(state_path),
            ]
        )
    assert state_path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("protected", ["input", "state"])
def test_cli_rejects_hard_link_alias_of_protected_files(tmp_path, protected):
    input_path = tmp_path / "input.json"
    state_path = write_selected_state(tmp_path, "garmin")
    input_path.write_text(json.dumps([activity("garmin", "g")]), encoding="utf-8")
    protected_path = input_path if protected == "input" else state_path
    alias_path = tmp_path / f"{protected}-alias.json"
    os.link(protected_path, alias_path)
    before = protected_path.read_text(encoding="utf-8")

    with pytest.raises(SystemExit, match="2"):
        main(
            [
                str(input_path),
                "--state",
                str(state_path),
                "--output",
                str(alias_path),
            ]
        )
    assert protected_path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("protected", ["input", "state"])
def test_cli_rejects_case_alias_on_case_insensitive_filesystem(tmp_path, protected):
    input_path = tmp_path / "Input.json"
    state_path = tmp_path / "State.json"
    state_path.write_text(json.dumps(selected_state("garmin")), encoding="utf-8")
    input_path.write_text(json.dumps([activity("garmin", "g")]), encoding="utf-8")
    protected_path = input_path if protected == "input" else state_path
    alias_path = tmp_path / protected_path.name.lower()
    if not alias_path.exists() or not os.path.samefile(protected_path, alias_path):
        pytest.skip("filesystem is case-sensitive")
    before = protected_path.read_text(encoding="utf-8")

    with pytest.raises(SystemExit, match="2"):
        main(
            [
                str(input_path),
                "--state",
                str(state_path),
                "--output",
                str(alias_path),
            ]
        )
    assert protected_path.read_text(encoding="utf-8") == before


def test_cli_scrubs_unreadable_input_and_state_paths(tmp_path, capsys):
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps([activity("garmin", "g")]), encoding="utf-8")
    state_path = write_selected_state(tmp_path, "garmin")

    assert main([str(tmp_path), "--state", str(state_path)]) == 2
    first_error = capsys.readouterr().err
    assert str(tmp_path) not in first_error
    assert "Traceback" not in first_error

    assert main([str(input_path), "--state", str(tmp_path)]) == 2
    second_error = capsys.readouterr().err
    assert str(tmp_path) not in second_error
    assert "Traceback" not in second_error
