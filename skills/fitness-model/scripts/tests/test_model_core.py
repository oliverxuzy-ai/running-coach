import sys, os, json, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from model_core import load_params, simulate_ensemble

SAMPLE = {  # paste the schema sample from the plan verbatim
  "meta": {"metric": "vo2max_display", "calibrated": "2026-07-09", "notes": "test"},
  "start_date": "2026-07-01", "end_date": "2026-12-31",
  "start_value": 40.0, "prior_peak": 42.0, "goal": 46.0,
  "weight_kg": 75.0, "per_kg": 0.55, "wl_realize": 0.92,
  "lag_weeks": 3, "measurement_sd": 1.6, "seed": 12345,
  "dynamics": {"ng_entry_weeks": 4, "ng_entry_mult": 0.85, "reclaim_decay": 0.15,
               "disrupt_weeks_min": 2, "disrupt_weeks_max": 6,
               "disrupt_drop_min": 0.4, "disrupt_drop_max": 1.2,
               "post_disrupt_boost": 1.3, "ramp_weeks": 2, "ramp_mult": 0.7},
  "priors": {
    "ceiling":      {"mean": 43.5, "sd": 1.5, "lo": 42.0, "hi": 48.0},
    "exec":         {"mean": 0.80, "sd": 0.12, "lo": 0.45, "hi": 1.0},
    "reclaim_rate": {"mean": 0.43, "sd": 0.12, "lo": 0.20, "hi": 0.72},
    "ng_factor":    {"mean": 0.34, "sd": 0.10, "lo": 0.12, "hi": 0.58},
    "wl_target_kg": {"mean": 0.0, "sd": 0.0, "lo": 0.0, "hi": 0.0},
    "p_disrupt":    {"mean": 0.022, "sd": 0.007, "lo": 0.008, "hi": 0.05}
  },
  "wl_rate_kg_per_week": 0.33,
  "n_sims": 2000
}


def _params(tmp_path, **overrides):
    p = copy.deepcopy(SAMPLE)
    p.update(overrides)
    f = tmp_path / "params.json"
    f.write_text(json.dumps(p))
    return load_params(str(f))


def test_load_params_rejects_missing_key(tmp_path):
    bad = copy.deepcopy(SAMPLE); del bad["prior_peak"]
    f = tmp_path / "p.json"; f.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="prior_peak"):
        load_params(str(f))


def test_seeded_determinism(tmp_path):
    p = _params(tmp_path)
    a, b = simulate_ensemble(p), simulate_ensemble(p)
    assert a["stats"] == b["stats"]
    assert a["weekly_percentiles"]["p50"] == b["weekly_percentiles"]["p50"]


def test_no_prior_peak_means_pure_new_ground(tmp_path):
    p = _params(tmp_path, prior_peak=39.0)     # below start -> clamped to start
    p["priors"]["p_disrupt"] = {"mean": 0.0, "sd": 0.0, "lo": 0.0, "hi": 0.0}  # disruptions off: reclaim must be exact
    r = simulate_ensemble(p)
    assert r["stats"]["p_reclaim"] == 100.0    # never below start without disruptions
    assert r["weekly_percentiles"]["p50"][-1] >= p["start_value"]


def test_trajectory_monotone_and_bounded_without_disruption(tmp_path):
    p = _params(tmp_path)
    p["priors"]["p_disrupt"] = {"mean": 0.0, "sd": 0.0, "lo": 0.0, "hi": 0.0}
    r = simulate_ensemble(p)
    p50 = r["weekly_percentiles"]["p50"]
    assert all(b >= a - 1e-9 for a, b in zip(p50, p50[1:]))      # non-decreasing
    assert p50[-1] <= p["priors"]["ceiling"]["hi"] + 1.0         # bounded by ceiling
