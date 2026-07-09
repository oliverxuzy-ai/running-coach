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
