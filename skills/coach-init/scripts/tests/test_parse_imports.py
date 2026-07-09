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
