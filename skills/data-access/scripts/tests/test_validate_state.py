import copy
import json
import os
import sys
from pathlib import Path

import pytest


SCRIPT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[4]
TEMPLATE = REPO_ROOT / "skills" / "coach-init" / "templates" / "data-sources-template.json"
sys.path.insert(0, os.fspath(SCRIPT_DIR))

from validate_state import (  # noqa: E402
    StateValidationError,
    main,
    validate_state,
    validate_transition,
)


def _state():
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _enable(state, provider="garmin", *, activity=False, recovery=False):
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    state["routing"]["enabled_providers"].append(provider)
    state["providers"][provider]["state"] = "healthy"
    for unselected in set(state["providers"]) - set(state["routing"]["enabled_providers"]):
        state["providers"][unselected]["state"] = "not_selected"
    if activity:
        state["providers"][provider]["capabilities"]["activity.list"] = "verified"
        state["routing"]["activity_primary"] = provider
        state["routing"]["activity_discovery"].append(provider)
    if recovery:
        state["providers"][provider]["capabilities"]["recovery.hrv"] = "verified"
        state["routing"]["recovery_primary"] = provider
        state["routing"]["recovery_metric_definitions"]["hrv"] = "provider-native/unknown"
    return state


def _assert_invalid(state, match):
    with pytest.raises(StateValidationError, match=match):
        validate_state(state)


def test_unprobed_template_is_valid():
    validate_state(_state())


def test_valid_enabled_activity_and_recovery_routing():
    state = _enable(_state(), activity=True, recovery=True)
    validate_state(state)


@pytest.mark.parametrize("timestamp", ["2026-07-13T19:34:56Z", "2026-07-13T12:34:56-07:00"])
def test_probed_at_accepts_timezone_aware_iso_timestamp(timestamp):
    state = _state()
    state["probed_at"] = timestamp
    for provider in state["providers"].values():
        provider["state"] = "not_selected"
    validate_state(state)


@pytest.mark.parametrize("timestamp", ["2026-07-13", "2026-07-13T12:34:56", 123])
def test_probed_at_rejects_missing_timezone_or_wrong_type(timestamp):
    state = _state()
    state["probed_at"] = timestamp
    _assert_invalid(state, "probed_at")


def test_enabled_provider_requires_probe_timestamp():
    state = _state()
    state["routing"]["enabled_providers"] = ["garmin"]
    _assert_invalid(state, "required after one or more providers are enabled")


@pytest.mark.parametrize("version", [True, 0, 2, "1"])
def test_schema_version_must_be_integer_one(version):
    state = _state()
    state["schema_version"] = version
    _assert_invalid(state, "schema_version")


def test_requires_exactly_the_supported_provider_entries():
    state = _state()
    state["providers"].pop("strava")
    _assert_invalid(state, r"providers\.strava: required field")


@pytest.mark.parametrize(
    ("field", "value"),
    [("state", "connected"), ("history_start", []), ("concurrency", "unbounded")],
)
def test_provider_field_enums_and_types(field, value):
    state = _state()
    state["providers"]["garmin"][field] = value
    _assert_invalid(state, field)


def test_not_selected_is_valid_only_with_all_capabilities_missing():
    state = _state()
    state["providers"]["garmin"]["state"] = "not_selected"
    validate_state(state)

    state["providers"]["garmin"]["capabilities"]["identity.read"] = "advertised"
    _assert_invalid(state, "not_selected requires all capabilities to be missing")


def test_not_selected_provider_cannot_be_enabled_or_discovered():
    state = _state()
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    state["providers"]["garmin"]["state"] = "not_selected"
    state["providers"]["garmin"]["capabilities"]["activity.list"] = "verified"
    state["routing"]["enabled_providers"] = ["garmin"]
    state["routing"]["activity_discovery"] = ["garmin"]
    with pytest.raises(StateValidationError) as exc_info:
        validate_state(state)
    message = str(exc_info.value)
    assert "not_selected provider cannot appear in enabled_providers" in message
    assert "not_selected provider cannot appear in activity_discovery" in message


def test_post_onboarding_unselected_providers_must_be_not_selected():
    state = _enable(_state(), activity=True)
    state["providers"]["strava"]["state"] = "unavailable"
    with pytest.raises(StateValidationError) as exc_info:
        validate_state(state)
    message = str(exc_info.value)
    assert "providers.strava.state" in message
    assert "must be not_selected after onboarding" in message

    for provider in ("strava", "whoop"):
        state["providers"][provider]["state"] = "not_selected"
    validate_state(state)


@pytest.mark.parametrize("value", ["discovered", None, 1])
def test_capability_state_uses_contract_enum(value):
    state = _state()
    state["providers"]["garmin"]["capabilities"]["activity.list"] = value
    _assert_invalid(state, r"activity\.list")


def test_all_capability_keys_are_required_and_unknown_ones_rejected():
    state = _state()
    state["providers"]["garmin"]["capabilities"].pop("activity.laps")
    state["providers"]["garmin"]["capabilities"]["activity.delete"] = "verified"
    with pytest.raises(StateValidationError) as exc_info:
        validate_state(state)
    assert "activity.laps: required field" in str(exc_info.value)
    assert "activity.delete: unknown field" in str(exc_info.value)


def test_provider_arrays_reject_unknowns_and_duplicates():
    state = _state()
    state["routing"]["enabled_providers"] = ["garmin", "garmin", "polar"]
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    with pytest.raises(StateValidationError) as exc_info:
        validate_state(state)
    assert "duplicate provider" in str(exc_info.value)
    assert "expected one of garmin, strava, whoop" in str(exc_info.value)


def test_activity_primary_must_be_enabled():
    state = _state()
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    for provider in state["providers"].values():
        provider["state"] = "not_selected"
    state["providers"]["garmin"]["state"] = "healthy"
    state["providers"]["garmin"]["capabilities"]["activity.list"] = "verified"
    state["routing"]["activity_primary"] = "garmin"
    with pytest.raises(StateValidationError) as exc_info:
        validate_state(state)
    message = str(exc_info.value)
    assert "selected provider must also appear in enabled_providers" in message
    assert "activity_discovery" not in message


def test_activity_discovery_requires_a_usable_provider_state():
    state = _enable(_state(), activity=True)
    state["providers"]["garmin"]["state"] = "unauthorized"
    _assert_invalid(state, r"must equal \[\] while activity_primary is not usable")


@pytest.mark.parametrize("invalid_primary", [[], {}, 1, "whoop"])
def test_activity_primary_rejects_malformed_or_unsupported_values(invalid_primary):
    state = _state()
    state["routing"]["activity_primary"] = invalid_primary
    _assert_invalid(state, "expected null or one of garmin, strava")


def test_activity_primary_null_requires_empty_discovery():
    state = _state()
    state["routing"]["activity_discovery"] = ["garmin"]
    _assert_invalid(state, r"must be \[\] when activity_primary is null")


def test_activity_primary_is_required_after_a_usable_provider_is_probed():
    state = _enable(_state(), activity=True)
    state["routing"]["activity_primary"] = None
    state["routing"]["activity_discovery"] = []
    _assert_invalid(state, "required after probing")


def test_activity_primary_can_remain_null_when_no_enabled_provider_is_usable():
    state = _enable(_state())
    validate_state(state)


def test_unusable_selected_primary_does_not_fallback_to_another_usable_provider():
    state = _enable(_state(), "garmin")
    state["routing"]["activity_primary"] = "garmin"
    state["providers"]["garmin"]["state"] = "unauthorized"
    state["routing"]["enabled_providers"].append("strava")
    state["providers"]["strava"]["state"] = "healthy"
    state["providers"]["strava"]["capabilities"]["activity.list"] = "verified"
    validate_state(state)


def test_activity_discovery_rejects_multiple_providers_even_when_both_are_usable():
    state = _enable(_state(), "garmin", activity=True)
    state["routing"]["enabled_providers"].append("strava")
    state["providers"]["strava"]["state"] = "healthy"
    state["providers"]["strava"]["capabilities"]["activity.list"] = "verified"
    state["routing"]["activity_discovery"].append("strava")
    _assert_invalid(state, r"must equal \['garmin'\]")


def test_activity_discovery_must_match_primary_even_if_other_provider_is_enabled():
    state = _enable(_state(), "garmin", activity=True)
    state["routing"]["enabled_providers"].append("strava")
    state["providers"]["strava"]["state"] = "healthy"
    state["providers"]["strava"]["capabilities"]["activity.list"] = "verified"
    state["routing"]["activity_discovery"] = ["strava"]
    _assert_invalid(state, r"must equal \['garmin'\]")


def test_unavailable_activity_primary_is_preserved_with_empty_discovery():
    state = _enable(_state())
    state["routing"]["activity_primary"] = "garmin"
    state["providers"]["garmin"]["state"] = "unauthorized"
    validate_state(state)


def test_usable_activity_primary_requires_its_single_discovery_entry():
    state = _enable(_state(), activity=True)
    state["routing"]["activity_discovery"] = []
    _assert_invalid(state, r"must equal \['garmin'\] while activity_primary is usable")


def test_unverified_activity_primary_requires_empty_discovery():
    state = _enable(_state(), activity=True)
    state["providers"]["garmin"]["capabilities"]["activity.list"] = "missing"
    _assert_invalid(state, r"must equal \[\] while activity_primary is not usable")


def test_degraded_activity_primary_with_verified_list_is_usable():
    state = _enable(_state(), activity=True)
    state["providers"]["garmin"]["state"] = "degraded"
    validate_state(state)


def test_strava_can_be_the_only_activity_primary_while_garmin_remains_enabled():
    state = _enable(_state(), "strava", activity=True)
    state["routing"]["enabled_providers"].append("garmin")
    state["providers"]["garmin"]["state"] = "healthy"
    validate_state(state)


def test_recovery_primary_must_be_enabled():
    state = _state()
    state["probed_at"] = "2026-07-13T12:34:56-07:00"
    state["routing"]["recovery_primary"] = "garmin"
    state["routing"]["recovery_metric_definitions"]["hrv"] = "RMSSD"
    _assert_invalid(state, "must also appear in enabled_providers")


@pytest.mark.parametrize("invalid_primary", [[], {}, "strava"])
def test_recovery_primary_rejects_malformed_or_unsupported_values(invalid_primary):
    state = _state()
    state["routing"]["recovery_primary"] = invalid_primary
    _assert_invalid(state, "expected null or one of garmin, whoop")


def test_whoop_remains_a_valid_recovery_primary():
    validate_state(_enable(_state(), "whoop", recovery=True))


def test_recovery_metric_definitions_and_primary_are_consistent():
    state = _state()
    state["routing"]["recovery_metric_definitions"]["hrv"] = "RMSSD"
    _assert_invalid(state, "must be null without a recovery_primary")

    state = _enable(_state(), recovery=True)
    state["routing"]["recovery_metric_definitions"]["hrv"] = None
    _assert_invalid(state, "required when recovery.hrv is verified")


def test_recovery_definitions_are_independent_and_follow_verified_capabilities():
    state = _enable(_state(), recovery=True)
    state["providers"]["garmin"]["capabilities"]["recovery.rhr"] = "verified"
    state["routing"]["recovery_metric_definitions"]["rhr"] = (
        "Garmin provider-native daily resting heart rate"
    )
    validate_state(state)

    state["routing"]["recovery_metric_definitions"]["sleep"] = "main sleep"
    _assert_invalid(state, "must be null until recovery.sleep is verified")


def test_unusable_recovery_primary_and_metric_identity_are_preserved():
    state = _enable(_state(), recovery=True)
    state["providers"]["garmin"]["capabilities"]["recovery.hrv"] = "missing"
    validate_state(state)


def test_unauthorized_recovery_primary_is_preserved():
    state = _enable(_state(), recovery=True)
    state["providers"]["garmin"]["state"] = "unauthorized"
    validate_state(state)


def test_unusable_recovery_primary_allows_existing_metric_definitions():
    state = _enable(_state(), recovery=True)
    state["providers"]["garmin"]["state"] = "unavailable"
    state["providers"]["garmin"]["capabilities"]["recovery.hrv"] = "missing"
    state["routing"]["recovery_metric_definitions"] = {
        "rhr": "provider-native resting heart rate",
        "hrv": "provider-native HRV baseline",
        "sleep": "provider-native main sleep",
    }
    validate_state(state)


def test_unusable_recovery_primary_still_rejects_empty_metric_definitions():
    state = _enable(_state(), recovery=True)
    state["providers"]["garmin"]["state"] = "unauthorized"
    state["routing"]["recovery_metric_definitions"]["hrv"] = "  "
    _assert_invalid(state, "expected a non-empty string or null")


def test_transition_retains_failed_activity_primary_without_fallback():
    previous = _enable(_state(), "garmin", activity=True)
    current = copy.deepcopy(previous)
    current["providers"]["garmin"]["state"] = "unauthorized"
    current["routing"]["activity_discovery"] = []
    _enable(current, "strava")
    current["providers"]["strava"]["capabilities"]["activity.list"] = "verified"

    validate_transition(previous, current)


def test_transition_rejects_activity_primary_change_without_authorization():
    previous = _enable(_state(), "garmin", activity=True)
    current = copy.deepcopy(previous)
    _enable(current, "strava")
    current["providers"]["strava"]["capabilities"]["activity.list"] = "verified"
    current["routing"]["activity_primary"] = "strava"
    current["routing"]["activity_discovery"] = ["strava"]

    with pytest.raises(StateValidationError, match="explicit user authorization"):
        validate_transition(previous, current)
    validate_transition(previous, current, allow_activity_primary_change=True)


def test_transition_rejects_new_unusable_activity_primary_even_when_authorized():
    previous = _enable(_state(), "garmin", activity=True)
    current = copy.deepcopy(previous)
    _enable(current, "strava")
    current["routing"]["activity_primary"] = "strava"
    current["routing"]["activity_discovery"] = []

    with pytest.raises(StateValidationError, match="newly selected provider must be usable"):
        validate_transition(previous, current, allow_activity_primary_change=True)


def test_transition_rejects_recovery_primary_change_without_authorization():
    previous = _enable(_state(), "whoop", recovery=True)
    current = copy.deepcopy(previous)
    _enable(current, "garmin", recovery=True)

    with pytest.raises(StateValidationError, match="explicit user authorization"):
        validate_transition(previous, current)
    validate_transition(previous, current, allow_recovery_primary_change=True)


def test_transition_rejects_new_unusable_recovery_primary_even_when_authorized():
    previous = _enable(_state(), "whoop", recovery=True)
    current = copy.deepcopy(previous)
    _enable(current, "garmin")
    current["routing"]["recovery_primary"] = "garmin"

    with pytest.raises(StateValidationError, match="newly selected provider must be usable"):
        validate_transition(previous, current, allow_recovery_primary_change=True)


def test_transition_preserves_recovery_definitions_during_outage():
    previous = _enable(_state(), "whoop", recovery=True)
    current = copy.deepcopy(previous)
    current["providers"]["whoop"]["state"] = "unauthorized"
    current["providers"]["whoop"]["capabilities"]["recovery.hrv"] = "missing"
    current["routing"]["recovery_metric_definitions"]["hrv"] = None

    validate_state(current)
    with pytest.raises(StateValidationError, match="must remain unchanged"):
        validate_transition(previous, current)


def test_recovery_fallback_is_always_null():
    state = _state()
    state["routing"]["recovery_fallback"] = "garmin"
    _assert_invalid(state, "recovery cannot be spliced")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("client_secret", "do-not-store", "secret-bearing keys"),
        ("accessToken", "do-not-store", "secret-bearing keys"),
        ("note", "mcp__garmin__get_activity", "raw MCP tool names"),
        ("note", "/Users/example/bin/server", "absolute paths"),
        ("note", "Bearer abcdefghijklmnop", "credential-like values"),
    ],
)
def test_rejects_secrets_raw_tool_names_and_absolute_paths(field, value, message):
    state = _state()
    state[field] = value
    _assert_invalid(state, message)


def test_validation_does_not_mutate_input():
    state = _enable(_state(), activity=True)
    before = copy.deepcopy(state)
    validate_state(state)
    assert state == before


def test_cli_returns_zero_for_valid_file(tmp_path, capsys):
    path = tmp_path / "data-sources.json"
    path.write_text(json.dumps(_state()), encoding="utf-8")
    assert main([os.fspath(path)]) == 0
    assert "valid data-sources state" in capsys.readouterr().out


def test_cli_returns_one_for_invalid_json(tmp_path, capsys):
    path = tmp_path / "data-sources.json"
    path.write_text("{bad", encoding="utf-8")
    assert main([os.fspath(path)]) == 1
    assert "invalid JSON" in capsys.readouterr().err


def test_cli_scrubs_unreadable_state_path(tmp_path, capsys):
    assert main([os.fspath(tmp_path)]) == 1
    error = capsys.readouterr().err
    assert os.fspath(tmp_path) not in error
    assert "Traceback" not in error


def test_cli_transition_requires_explicit_primary_change_authorization(tmp_path, capsys):
    previous = _enable(_state(), "garmin", activity=True)
    current = copy.deepcopy(previous)
    _enable(current, "strava")
    current["providers"]["strava"]["capabilities"]["activity.list"] = "verified"
    current["routing"]["activity_primary"] = "strava"
    current["routing"]["activity_discovery"] = ["strava"]
    previous_path = tmp_path / "previous.json"
    current_path = tmp_path / "candidate.json"
    previous_path.write_text(json.dumps(previous), encoding="utf-8")
    current_path.write_text(json.dumps(current), encoding="utf-8")

    assert main([os.fspath(current_path), "--previous", os.fspath(previous_path)]) == 1
    assert "explicit user authorization" in capsys.readouterr().err
    assert main(
        [
            os.fspath(current_path),
            "--previous",
            os.fspath(previous_path),
            "--allow-activity-primary-change",
        ]
    ) == 0


def test_cli_primary_change_flag_requires_previous_state():
    with pytest.raises(SystemExit, match="2"):
        main(["candidate.json", "--allow-activity-primary-change"])


def test_cli_transition_rejects_same_file_as_candidate_and_previous(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps(_state()), encoding="utf-8")

    with pytest.raises(SystemExit, match="2"):
        main([os.fspath(path), "--previous", os.fspath(path)])


def test_cli_transition_rejects_hard_link_alias_of_previous(tmp_path):
    previous = tmp_path / "previous.json"
    candidate = tmp_path / "candidate.json"
    previous.write_text(json.dumps(_state()), encoding="utf-8")
    os.link(previous, candidate)

    with pytest.raises(SystemExit, match="2"):
        main([os.fspath(candidate), "--previous", os.fspath(previous)])


def test_cli_transition_rejects_case_alias_on_case_insensitive_filesystem(tmp_path):
    previous = tmp_path / "State.json"
    candidate = tmp_path / "state.json"
    previous.write_text(json.dumps(_state()), encoding="utf-8")
    if not candidate.exists() or not os.path.samefile(previous, candidate):
        pytest.skip("filesystem is case-sensitive")

    with pytest.raises(SystemExit, match="2"):
        main([os.fspath(candidate), "--previous", os.fspath(previous)])
