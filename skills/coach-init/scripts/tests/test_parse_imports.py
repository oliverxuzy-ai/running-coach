import sys, os, json, textwrap
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from parse_imports import parse_csv, merge_records


def _write(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return str(p)


def test_parse_csv_flexible_headers(tmp_path):
    p = _write(tmp_path, "wellness.csv", """\
        Date,Resting Heart Rate,"HRV (SDNN, ms)",Sleep Hours
        2026-06-01,52,48.5,6.2
        2026-06-02,54,,7.1
    """)
    recs = parse_csv(p)
    assert recs[0]["date"] == "2026-06-01"
    assert recs[0]["rhr"] == 52
    assert recs[0]["hrv_ms"] == 48.5
    assert recs[0]["hrv_type"] == "SDNN"       # inferred from header
    assert recs[0]["sleep_hours"] == 6.2
    assert "hrv_ms" not in recs[1]              # empty cell -> key absent


def test_parse_csv_rejects_file_without_date_column(tmp_path):
    p = _write(tmp_path, "bad.csv", "rhr,hrv\n52,48\n")
    with pytest.raises(ValueError, match="date column"):
        parse_csv(p)


def test_merge_records_prefers_non_null_and_merges_by_date():
    a = [{"date": "2026-06-01", "rhr": 52}]
    b = [{"date": "2026-06-01", "sleep_hours": 6.0}, {"date": "2026-06-02", "rhr": 54}]
    merged = merge_records([a, b])
    assert merged["2026-06-01"] == {"date": "2026-06-01", "rhr": 52, "sleep_hours": 6.0}
    assert merged["2026-06-02"]["rhr"] == 54


def test_normalize_date_slash_format(tmp_path):
    p = _write(tmp_path, "us.csv", "date,rhr\n06/01/2026,52\n")
    assert parse_csv(p)[0]["date"] == "2026-06-01"


def test_normalize_date_rejects_unknown_format(tmp_path):
    p = _write(tmp_path, "bad_date.csv", "date,rhr\n01-06-2026,52\n")
    with pytest.raises(ValueError, match="unrecognized date"):
        parse_csv(p)


APPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<HealthData>
 <Record type="HKQuantityTypeIdentifierRestingHeartRate" unit="count/min"
   startDate="2026-06-01 08:00:00 -0700" endDate="2026-06-01 08:00:00 -0700" value="52"/>
 <Record type="HKQuantityTypeIdentifierHeartRateVariabilitySDNN" unit="ms"
   startDate="2026-06-01 07:00:00 -0700" endDate="2026-06-01 07:05:00 -0700" value="44"/>
 <Record type="HKQuantityTypeIdentifierHeartRateVariabilitySDNN" unit="ms"
   startDate="2026-06-01 22:00:00 -0700" endDate="2026-06-01 22:05:00 -0700" value="52"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisAsleepCore"
   startDate="2026-06-01 02:30:00 -0700" endDate="2026-06-01 06:30:00 -0700"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisAsleepDeep"
   startDate="2026-06-01 06:30:00 -0700" endDate="2026-06-01 08:45:00 -0700"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisInBed"
   startDate="2026-06-01 02:00:00 -0700" endDate="2026-06-01 02:30:00 -0700"/>
</HealthData>
"""

def test_parse_apple_health_xml(tmp_path):
    from parse_imports import parse_apple_health_xml
    p = _write(tmp_path, "export.xml", APPLE_XML)
    recs = {r["date"]: r for r in parse_apple_health_xml(p)}
    day = recs["2026-06-01"]
    assert day["rhr"] == 52
    assert day["hrv_ms"] == 48.0            # mean(44, 52)
    assert day["hrv_type"] == "SDNN"
    assert day["sleep_hours"] == 6.25       # 4h core + 2.25h deep; InBed excluded


APPLE_XML_CROSS_MIDNIGHT = """<?xml version="1.0" encoding="UTF-8"?>
<HealthData>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisAsleepCore"
   startDate="2026-06-01 23:30:00 -0700" endDate="2026-06-02 02:30:00 -0700"/>
</HealthData>
"""

def test_apple_sleep_attributed_to_wake_date(tmp_path):
    from parse_imports import parse_apple_health_xml
    p = _write(tmp_path, "cross.xml", APPLE_XML_CROSS_MIDNIGHT)
    recs = {r["date"]: r for r in parse_apple_health_xml(p)}
    assert "2026-06-01" not in recs
    assert recs["2026-06-02"]["sleep_hours"] == 3.0


def test_extract_fit_scavenges_rhr_and_max_hr():
    from parse_imports import _extract_fit
    from datetime import datetime, timezone
    frames = [
        ("monitoring", {"resting_heart_rate": 51,
                        "timestamp": datetime(2026, 6, 1, 8, 0, tzinfo=timezone.utc)}),
        ("record", {"heart_rate": 171,
                    "timestamp": datetime(2026, 6, 1, 18, 0, tzinfo=timezone.utc)}),
        ("record", {"heart_rate": 183,
                    "timestamp": datetime(2026, 6, 1, 18, 5, tzinfo=timezone.utc)}),
        ("record", {"timestamp": datetime(2026, 6, 1, 18, 6, tzinfo=timezone.utc)}),  # no HR
    ]
    recs = {r["date"]: r for r in _extract_fit(frames)}
    assert recs["2026-06-01"]["rhr"] == 51
    assert recs["2026-06-01"]["max_hr"] == 183


def test_summarize_baselines_and_short_history_warning():
    from parse_imports import summarize
    merged = {}
    for i in range(1, 11):                       # only 10 days -> short history
        d = f"2026-06-{i:02d}"
        merged[d] = {"date": d, "rhr": 50 + (i % 3), "hrv_ms": 45.0 + i,
                     "hrv_type": "RMSSD", "sleep_hours": 6.0, "max_hr": 180}
    s = summarize(merged)
    assert s["rhr_baseline_30d"] == 51           # median of 50,51,52 pattern
    assert s["hrv_type"] == "RMSSD"
    assert s["max_hr_observed"] == 180
    assert s["window_days"] == 10
    assert any("short history" in w for w in s["warnings"])


def test_cli_writes_output_and_survives_bad_file(tmp_path, capsys):
    from parse_imports import main
    good = _write(tmp_path, "ok.csv", "date,rhr\n2026-06-01,52\n")
    bad = _write(tmp_path, "broken.fit", "not a fit file")
    out = tmp_path / "baseline-history.json"
    rc = main([good, bad, "-o", str(out)])
    assert rc == 0                               # one source succeeded
    data = json.loads(out.read_text())
    assert data["records"][0]["rhr"] == 52
    assert data["summary"]["window_days"] == 1
    assert "broken.fit" in capsys.readouterr().err


def test_cli_fails_when_nothing_parses(tmp_path):
    from parse_imports import main
    bad = _write(tmp_path, "broken.fit", "nope")
    assert main([bad, "-o", str(tmp_path / "x.json")]) == 1
