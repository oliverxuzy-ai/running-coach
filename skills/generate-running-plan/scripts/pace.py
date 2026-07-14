#!/usr/bin/env python3
"""Convert current-ability results and paces without inventing training offsets."""

from __future__ import annotations

import argparse
import json
import re
import sys


METRES_PER_MILE = 1609.344
PACE_PATTERN = re.compile(r"^(\d+):([0-5]\d)/(km|mile)$")


class PaceError(ValueError):
    pass


def parse_clock(value: str) -> float:
    parts = value.split(":")
    if len(parts) not in {2, 3} or not all(part.isdigit() for part in parts):
        raise PaceError("time must be MM:SS or H:MM:SS")
    numbers = [int(part) for part in parts]
    if numbers[-1] >= 60 or (len(numbers) == 3 and numbers[-2] >= 60):
        raise PaceError("seconds and the minute field in H:MM:SS must be below 60")
    if len(numbers) == 2:
        minutes, seconds = numbers
        total = minutes * 60 + seconds
    else:
        hours, minutes, seconds = numbers
        total = hours * 3600 + minutes * 60 + seconds
    if total <= 0:
        raise PaceError("time must be positive")
    return float(total)


def parse_pace(value: str) -> float:
    match = PACE_PATTERN.fullmatch(value.strip())
    if not match:
        raise PaceError("pace must be MM:SS/km or MM:SS/mile")
    minutes, seconds, unit = match.groups()
    seconds_per_unit = int(minutes) * 60 + int(seconds)
    if seconds_per_unit <= 0:
        raise PaceError("pace must be positive")
    return seconds_per_unit if unit == "km" else seconds_per_unit / (METRES_PER_MILE / 1000)


def format_clock(seconds: float) -> str:
    rounded = int(round(seconds))
    hours, remainder = divmod(rounded, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def pace_summary(seconds_per_km: float) -> dict:
    seconds_per_mile = seconds_per_km * (METRES_PER_MILE / 1000)
    return {
        "seconds_per_km": round(seconds_per_km, 3),
        "pace_per_km": f"{format_clock(seconds_per_km)}/km",
        "pace_per_mile": f"{format_clock(seconds_per_mile)}/mile",
    }


def split_summary(seconds_per_km: float, distances_m: list[int]) -> list[dict]:
    rows = []
    for distance_m in distances_m:
        if distance_m <= 0:
            raise PaceError("split distances must be positive integers")
        seconds = seconds_per_km * distance_m / 1000
        rows.append(
            {
                "distance_m": distance_m,
                "seconds": round(seconds, 3),
                "display": format_clock(seconds),
            }
        )
    return rows


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    result_parser = subparsers.add_parser("result", help="Convert a current race or time-trial result to average pace")
    result_parser.add_argument("--distance-km", required=True, type=float)
    result_parser.add_argument("--time", required=True, help="MM:SS or H:MM:SS")
    result_parser.add_argument("--splits-m", nargs="*", type=int, default=[])

    split_parser = subparsers.add_parser("splits", help="Calculate repeat splits from an already selected pace")
    split_parser.add_argument("--pace", required=True, help="MM:SS/km or MM:SS/mile")
    split_parser.add_argument("--distances-m", nargs="+", required=True, type=int)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.command == "result":
            if args.distance_km <= 0:
                raise PaceError("distance-km must be positive")
            seconds_per_km = parse_clock(args.time) / args.distance_km
            distances = args.splits_m
            source = {"distance_km": args.distance_km, "time": args.time}
        else:
            seconds_per_km = parse_pace(args.pace)
            distances = args.distances_m
            source = {"pace": args.pace}
        output = {
            "source": source,
            **pace_summary(seconds_per_km),
            "splits": split_summary(seconds_per_km, distances),
            "interpretation": "Arithmetic conversion only; this does not select a training pace domain.",
        }
    except PaceError as exc:
        print(f"INPUT_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
