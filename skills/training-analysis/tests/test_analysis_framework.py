from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_main_skill_routes_through_shared_and_provider_references():
    skill = (ROOT / "SKILL.md").read_text()

    for reference in (
        "references/reporting-standards.md",
        "references/scenario-checklists.md",
        "references/provider-analysis.md",
        "references/training-load.md",
    ):
        assert reference in skill

    assert "routing.activity_primary" in skill
    assert "do not ask the user to choose an analysis style" in skill
    assert "always finish with the Coach Summary" in skill


def test_shared_framework_is_provider_neutral_and_routes_provider_details():
    reporting = (ROOT / "references/reporting-standards.md").read_text()
    scenarios = (ROOT / "references/scenario-checklists.md").read_text()
    providers = (ROOT / "references/provider-analysis.md").read_text()

    assert "regardless of whether Garmin or Strava" in reporting
    assert "Always end the report with this section" in reporting
    assert "Interval / VO2max" in scenarios
    assert "Tempo / Threshold" in scenarios
    assert "Easy / Recovery" in scenarios
    assert "LSD / Long Run" in scenarios
    assert "Treadmill / Indoor" in scenarios
    assert "## Garmin Primary" in providers
    assert "## Strava Primary" in providers
    assert "Never query the other enabled provider" in providers
    assert "does not by itself prove glycogen economy" in providers


def test_progressive_load_details_stay_out_of_main_skill():
    skill = (ROOT / "SKILL.md").read_text()
    load_reference = (ROOT / "references/training-load.md").read_text()

    assert "TRIMP/rTSS/sRPE" in skill
    assert "Banister TRIMP" not in skill
    assert "Foster monotony" not in skill
    assert "Banister TRIMP" in load_reference
    assert "Foster monotony" in load_reference
