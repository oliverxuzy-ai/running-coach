import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from test_model_core import SAMPLE  # reuse the sample params
from gen_forecast import main


def test_generates_html_with_stats(tmp_path):
    (tmp_path / "model").mkdir()
    (tmp_path / "model" / "params.json").write_text(json.dumps({**SAMPLE, "n_sims": 500}))
    hist = {"metric": "vo2max_display", "source_device": "test",
            "points": [{"date": "2026-06-01", "value": 39.0},
                       {"date": "2026-07-01", "value": 40.0, "milestone": "start"}]}
    (tmp_path / "model" / "fitness-history.json").write_text(json.dumps(hist))
    rc = main(["--workspace", str(tmp_path)])
    assert rc == 0
    html = (tmp_path / "model" / "forecast.html").read_text()
    assert "chart.js" in html.lower() or "chart.umd" in html
    assert '"p50"' in html            # embedded forecast bands
    assert "Assumptions" in html      # honesty block is mandatory
