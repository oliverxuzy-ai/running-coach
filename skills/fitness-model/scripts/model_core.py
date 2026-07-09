#!/usr/bin/env python3
"""Staircase fitness model: reclaim regime (below prior peak) + new-ground
regime (exponential approach to a sampled ceiling), disruption events,
optional weight-loss bonus, and an EMA measurement lag.

All calibration lives in params.json (schema in the repo plan / SKILL.md).
Honesty rule: outputs must always be reported with their assumptions.

params.json schema
------------------
{
  "meta": {"metric": <str>, "calibrated": <ISO date str>, "notes": <str>},
  "start_date": <ISO date str>, "end_date": <ISO date str>,
  "start_value": <float>, "prior_peak": <float>, "goal": <float>,
  "weight_kg": <float>, "per_kg": <float>, "wl_realize": <float>,
  "lag_weeks": <int>, "measurement_sd": <float>, "seed": <int>,
  "dynamics": {"ng_entry_weeks": <int>, "ng_entry_mult": <float>,
               "reclaim_decay": <float>,
               "disrupt_weeks_min": <int>, "disrupt_weeks_max": <int>,
               "disrupt_drop_min": <float>, "disrupt_drop_max": <float>,
               "post_disrupt_boost": <float>, "ramp_weeks": <int>,
               "ramp_mult": <float>},
  "priors": {  # each: {"mean","sd","lo","hi"}; sd==0 -> fixed at mean
    "ceiling": {...}, "exec": {...}, "reclaim_rate": {...},
    "ng_factor": {...}, "wl_target_kg": {...}, "p_disrupt": {...}
  },
  "wl_rate_kg_per_week": <float>, "n_sims": <int>
}
"""
import json
from datetime import date

import numpy as np

REQUIRED = ["start_date", "end_date", "start_value", "prior_peak", "goal",
            "per_kg", "wl_realize", "lag_weeks", "measurement_sd", "seed",
            "dynamics", "priors", "wl_rate_kg_per_week", "n_sims"]


def load_params(path):
    with open(path, encoding="utf-8") as f:
        p = json.load(f)
    missing = [k for k in REQUIRED if k not in p]
    if missing:
        raise ValueError(f"params.json missing keys: {missing}")
    p["effective_prior_peak"] = max(p["prior_peak"], p["start_value"])
    d0, d1 = date.fromisoformat(p["start_date"]), date.fromisoformat(p["end_date"])
    p["n_weeks"] = max(1, round((d1 - d0).days / 7))
    return p


def _draw(rng, prior):
    if prior["sd"] == 0:
        return float(prior["mean"])
    return float(np.clip(rng.normal(prior["mean"], prior["sd"]), prior["lo"], prior["hi"]))


def sample_params(p, rng):
    return {name: _draw(rng, prior) for name, prior in p["priors"].items()}


def grow(V, s, p, weeks_in_ng):
    sv, pp, dyn = p["start_value"], p["effective_prior_peak"], p["dynamics"]
    if V < pp:
        prog = (V - sv) / max(pp - sv, 1e-9)
        return s["reclaim_rate"] * s["exec"] * (1 - dyn["reclaim_decay"] * max(0.0, prog))
    head = max(0.0, s["ceiling"] - V)
    span = max(0.5, s["ceiling"] - pp)
    g = s["ng_factor"] * s["exec"] * (head / span)
    if weeks_in_ng < dyn["ng_entry_weeks"]:
        g *= dyn["ng_entry_mult"]
    return g


def simulate_one(p, s, rng):
    dyn = p["dynamics"]
    V, kg = p["start_value"], 0.0
    dl, dd, boost, wng = 0, 0.0, 0, 0
    raw = []
    for wk in range(p["n_weeks"]):
        if dl == 0 and rng.random() < s["p_disrupt"]:
            dl = int(rng.integers(dyn["disrupt_weeks_min"], dyn["disrupt_weeks_max"]))
            dd = rng.uniform(dyn["disrupt_drop_min"], dyn["disrupt_drop_max"])
        if dl > 0:
            V = max(p["start_value"] - 2.0, V - dd); dl -= 1
            if dl == 0:
                boost = 2
        else:
            g = grow(V, s, p, wng)
            if V < p["effective_prior_peak"] and wk < dyn["ramp_weeks"]:
                g *= dyn["ramp_mult"]
            if boost > 0:
                g *= dyn["post_disrupt_boost"]; boost -= 1
            V += max(0.0, g)
        wng = wng + 1 if V >= p["effective_prior_peak"] else 0
        if kg < s["wl_target_kg"]:
            kg = min(s["wl_target_kg"], kg + p["wl_rate_kg_per_week"] * (0.6 + 0.4 * s["exec"]))
        raw.append(V + p["per_kg"] * kg * p["wl_realize"])
    ema_alpha = 1 - np.exp(-1 / p["lag_weeks"])
    ema, reported = p["start_value"], []
    for r in raw:
        ema += ema_alpha * (r - ema)
        reported.append(ema)
    return np.array(reported)


def simulate_ensemble(p, n=None):
    n = n or p["n_sims"]
    rng = np.random.default_rng(p["seed"])
    trajs = np.empty((n, p["n_weeks"]))
    for i in range(n):
        trajs[i] = simulate_one(p, sample_params(p, rng), rng)
    ye = trajs[:, -1]
    ye_noisy = ye + rng.normal(0, p["measurement_sd"], n)
    pct = {f"p{q}": [round(float(v), 2) for v in np.percentile(trajs, q, axis=0)]
           for q in (10, 25, 50, 75, 90)}
    stats = {
        "p_goal_sticky": round(float((ye >= p["goal"]).mean() * 100), 1),
        "p_goal_noisy": round(float((ye_noisy >= p["goal"]).mean() * 100), 1),
        "p_reclaim": round(float((ye >= p["effective_prior_peak"]).mean() * 100), 1),
        "final_p10": round(float(np.percentile(ye, 10)), 1),
        "final_p50": round(float(np.percentile(ye, 50)), 1),
        "final_p90": round(float(np.percentile(ye, 90)), 1),
    }
    return {"weekly_percentiles": pct, "stats": stats, "n_weeks": p["n_weeks"]}
