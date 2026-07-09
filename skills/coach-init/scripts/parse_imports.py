#!/usr/bin/env python3
"""Normalize watch/health exports into baseline-history.json for coach-init.

Supported inputs: generic wellness CSV (Garmin Connect and hand-made),
Apple Health export.xml, Garmin/COROS/Suunto .fit (added in later tasks).
Output DayRecord keys: date, rhr, hrv_ms, hrv_type, sleep_hours, max_hr.
"""
import csv
import re

COLUMN_ALIASES = {
    "date": ["date", "day", "calendar date", "calendar_date"],
    "rhr": ["rhr", "resting heart rate", "resting_heart_rate", "restingheartrate", "resting hr"],
    "hrv_ms": ["hrv", "hrv_ms", "heart rate variability", "hrv (sdnn, ms)", "hrv (rmssd, ms)", "hrv (ms)"],
    "sleep_hours": ["sleep", "sleep hours", "sleep_hours", "sleep duration (h)", "sleep_duration_h"],
    "max_hr": ["max_hr", "max hr", "maxhr", "max heart rate"],
}


def _canon(header):
    h = header.strip().lower()
    for key, aliases in COLUMN_ALIASES.items():
        if h in aliases:
            return key
    return None


def _hrv_type_from_header(header):
    h = header.lower()
    if "sdnn" in h:
        return "SDNN"
    if "rmssd" in h:
        return "RMSSD"
    return "unknown"


def parse_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        colmap, hrv_type = {}, "unknown"
        for raw in reader.fieldnames or []:
            key = _canon(raw)
            if key:
                colmap[raw] = key
                if key == "hrv_ms":
                    hrv_type = _hrv_type_from_header(raw)
        if "date" not in colmap.values():
            raise ValueError(f"{path}: no recognizable date column "
                             f"(headers: {reader.fieldnames})")
        records = []
        for row in reader:
            rec = {}
            for raw, key in colmap.items():
                val = (row.get(raw) or "").strip()
                if not val:
                    continue
                if key == "date":
                    rec["date"] = _normalize_date(val)
                elif key in ("rhr", "max_hr"):
                    rec[key] = int(round(float(val)))
                else:
                    rec[key] = float(val)
            if "hrv_ms" in rec:
                rec["hrv_type"] = hrv_type
            if rec.get("date"):
                records.append(rec)
        return records


def _normalize_date(s):
    s = s.strip()[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    raise ValueError(f"unrecognized date format: {s!r}")


def merge_records(record_lists):
    merged = {}
    for records in record_lists:
        for rec in records:
            day = merged.setdefault(rec["date"], {"date": rec["date"]})
            for k, v in rec.items():
                if k != "date" and k not in day:
                    day[k] = v
    return merged


import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime

_APPLE_ASLEEP_PREFIX = "HKCategoryValueSleepAnalysisAsleep"


def parse_apple_health_xml(path):
    rhr, hrv, sleep_s = {}, defaultdict(list), defaultdict(float)
    for _, elem in ET.iterparse(path, events=("end",)):
        if elem.tag != "Record":
            elem.clear()
            continue
        rtype = elem.get("type", "")
        start = elem.get("startDate", "")[:10]
        if rtype == "HKQuantityTypeIdentifierRestingHeartRate":
            rhr[start] = int(round(float(elem.get("value"))))
        elif rtype == "HKQuantityTypeIdentifierHeartRateVariabilitySDNN":
            hrv[start].append(float(elem.get("value")))
        elif rtype == "HKCategoryTypeIdentifierSleepAnalysis":
            val = elem.get("value", "")
            if val.startswith(_APPLE_ASLEEP_PREFIX) or val == "HKCategoryValueSleepAnalysisAsleepUnspecified":
                fmt = "%Y-%m-%d %H:%M:%S %z"
                t0 = datetime.strptime(elem.get("startDate"), fmt)
                t1 = datetime.strptime(elem.get("endDate"), fmt)
                # attribute the whole interval to the wake date
                sleep_s[t1.strftime("%Y-%m-%d")] += (t1 - t0).total_seconds()
        elem.clear()
    days = set(rhr) | set(hrv) | set(sleep_s)
    out = []
    for d in sorted(days):
        rec = {"date": d}
        if d in rhr:
            rec["rhr"] = rhr[d]
        if d in hrv:
            rec["hrv_ms"] = round(sum(hrv[d]) / len(hrv[d]), 2)
            rec["hrv_type"] = "SDNN"
        if d in sleep_s:
            rec["sleep_hours"] = round(sleep_s[d] / 3600, 2)
        out.append(rec)
    return out


import argparse
import json
import statistics
import sys


def _fit_frames(path):
    """Yield (message_name, fields_dict) from a FIT file. Requires fitdecode."""
    import fitdecode
    with fitdecode.FitReader(path) as fit:
        for frame in fit:
            if isinstance(frame, fitdecode.FitDataMessage):
                yield frame.name, {f.name: f.value for f in frame.fields}


def _extract_fit(frames):
    rhr, max_hr = {}, {}
    for name, fields in frames:
        ts = fields.get("timestamp") or fields.get("local_timestamp")
        if ts is None:
            continue
        day = ts.strftime("%Y-%m-%d")
        if fields.get("resting_heart_rate"):
            rhr[day] = int(fields["resting_heart_rate"])
        if name == "record" and fields.get("heart_rate"):
            max_hr[day] = max(max_hr.get(day, 0), int(fields["heart_rate"]))
    out = []
    for d in sorted(set(rhr) | set(max_hr)):
        rec = {"date": d}
        if d in rhr:
            rec["rhr"] = rhr[d]
        if d in max_hr:
            rec["max_hr"] = max_hr[d]
        out.append(rec)
    return out


def parse_fit(path):
    return _extract_fit(_fit_frames(path))


def summarize(merged):
    days = sorted(merged)
    s = {"window_days": len(days), "warnings": []}
    if not days:
        s["warnings"].append("no records parsed")
        return s
    last30 = days[-30:]
    rhrs = [merged[d]["rhr"] for d in last30 if "rhr" in merged[d]]
    if rhrs:
        s["rhr_baseline_30d"] = int(round(statistics.median(rhrs)))
    hrvs = [merged[d]["hrv_ms"] for d in last30 if "hrv_ms" in merged[d]]
    if hrvs:
        s["hrv_baseline"] = round(statistics.mean(hrvs), 1)
        if len(hrvs) >= 3 and statistics.mean(hrvs) > 0:
            s["hrv_cv"] = round(statistics.stdev(hrvs) / statistics.mean(hrvs), 3)
        types = {merged[d].get("hrv_type") for d in last30 if "hrv_ms" in merged[d]}
        types.discard(None)
        s["hrv_type"] = types.pop() if len(types) == 1 else "mixed"
    for label, n in (("sleep_mean_7d", 7), ("sleep_mean_30d", 30)):
        vals = [merged[d]["sleep_hours"] for d in days[-n:] if "sleep_hours" in merged[d]]
        if vals:
            s[label] = round(statistics.mean(vals), 2)
    max_hrs = [merged[d]["max_hr"] for d in days if "max_hr" in merged[d]]
    if max_hrs:
        s["max_hr_observed"] = max(max_hrs)
    if len(days) < 14:
        s["warnings"].append(f"short history: {len(days)} days < 14 — state the actual window used")
    return s


_PARSERS = {".csv": parse_csv, ".xml": parse_apple_health_xml, ".fit": parse_fit}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args(argv)
    lists, sources = [], []
    for path in args.inputs:
        ext = path.lower()[path.rfind("."):]
        parser = _PARSERS.get(ext)
        try:
            if parser is None:
                raise ValueError(f"unsupported extension {ext} (supported: {sorted(_PARSERS)})")
            recs = parser(path)
            lists.append(recs)
            sources.append({"file": path, "records": len(recs)})
        except Exception as e:  # noqa: BLE001 — per-file isolation is the point
            print(f"WARNING: skipping {path}: {e}", file=sys.stderr)
    if not lists:
        print("ERROR: no input file could be parsed", file=sys.stderr)
        return 1
    merged = merge_records(lists)
    out = {"records": [merged[d] for d in sorted(merged)],
           "summary": summarize(merged), "sources": sources}
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"wrote {args.output}: {len(merged)} days from {len(sources)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
