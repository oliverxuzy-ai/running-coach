#!/usr/bin/env python3
"""Audit the static pace-calibration skill bundle or a runtime result."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT_DIR))

from calibrate import (  # noqa: E402
    CalibrationInputError,
    evaluate,
    is_inside_plugin,
    load_json,
    validate_input,
)


TEXT_SUFFIXES = {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".toml"}
REQUIRED_FILES = {
    "SKILL.md",
    "agents/openai.yaml",
    "references/benchmark-protocols.md",
    "references/calibration-input.schema.json",
    "references/calibration-output.schema.json",
    "references/calibration-rules.md",
    "references/input-contract.md",
    "references/output-contract.md",
    "references/pace-state-template.json",
    "references/pace-state.schema.json",
    "references/science-boundaries.md",
    "scripts/apply_state.py",
    "scripts/audit.py",
    "scripts/calibrate.py",
    "tests/test_recalibrate.py",
}
PRIVACY_PATTERNS = {
    "absolute_user_path": re.compile(r"/Users/|[A-Za-z]:\\\\Users\\\\"),
    "email_address": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    "api_secret": re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|api[_-]?key\s*[:=]\s*['\"][^'\"]+)", re.IGNORECASE),
}


@dataclass
class AuditReport:
    scope: str
    checks: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def require(self, condition: bool, message: str) -> bool:
        self.checks += 1
        if not condition:
            self.errors.append(message)
        return condition

    @property
    def passed(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "status": "PASS" if self.passed else "FAIL",
            "checks": self.checks,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def read_text(path: Path, report: AuditReport) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        report.require(False, f"cannot read {path.relative_to(SKILL_ROOT)}: {exc}")
        return ""


def audit_skill_frontmatter(text: str, report: AuditReport) -> None:
    match = re.match(r"\A---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not report.require(match is not None, "SKILL.md must start with YAML frontmatter"):
        return
    lines = [line for line in match.group(1).splitlines() if line.strip()]
    keys = [line.split(":", 1)[0].strip() for line in lines if ":" in line]
    report.require(keys == ["name", "description"], "SKILL.md frontmatter must contain only name and description")
    report.require("name: recalibrate-running-paces" in match.group(1), "SKILL.md name mismatch")
    report.require("TODO" not in text, "SKILL.md contains TODO text")
    report.require(len(text.splitlines()) <= 500, "SKILL.md exceeds 500 lines")


def audit_json_file(path: Path, report: AuditReport) -> dict[str, Any] | None:
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        report.require(False, f"invalid JSON in {path.relative_to(SKILL_ROOT)}: {exc}")
        return None
    report.require(isinstance(parsed, dict), f"{path.name} must contain a JSON object")
    return parsed if isinstance(parsed, dict) else None


def audit_python(path: Path, report: AuditReport) -> None:
    source = read_text(path, report)
    if not source:
        return
    try:
        compile(source, str(path), "exec")
    except SyntaxError as exc:
        report.require(False, f"syntax error in {path.name}: {exc}")
    else:
        report.require(True, f"{path.name} compiles")


def audit_bundle() -> AuditReport:
    report = AuditReport("bundle")
    actual_files = {
        str(path.relative_to(SKILL_ROOT))
        for path in SKILL_ROOT.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    for required in sorted(REQUIRED_FILES):
        report.require(required in actual_files, f"missing required file: {required}")
    unexpected_runtime = [
        str(path.relative_to(SKILL_ROOT))
        for path in SKILL_ROOT.rglob("*")
        if path.is_file() and (path.suffix == ".pyc" or path.name == ".DS_Store")
    ]
    report.require(not unexpected_runtime, "generated/hidden files present: " + ", ".join(unexpected_runtime))

    skill_text = read_text(SKILL_ROOT / "SKILL.md", report)
    audit_skill_frontmatter(skill_text, report)
    agent_text = read_text(SKILL_ROOT / "agents" / "openai.yaml", report)
    report.require(
        "$running-coach:recalibrate-running-paces" in agent_text,
        "default prompt must mention $running-coach:recalibrate-running-paces",
    )
    report.require("display_name:" in agent_text and "short_description:" in agent_text, "agent metadata incomplete")

    input_schema = audit_json_file(SKILL_ROOT / "references" / "calibration-input.schema.json", report)
    output_schema = audit_json_file(SKILL_ROOT / "references" / "calibration-output.schema.json", report)
    state_schema = audit_json_file(SKILL_ROOT / "references" / "pace-state.schema.json", report)
    state_template = audit_json_file(SKILL_ROOT / "references" / "pace-state-template.json", report)
    if input_schema is not None:
        report.require(
            input_schema.get("properties", {}).get("schema_version", {}).get("const")
            == "running-pace-calibration-input.v1",
            "input schema version mismatch",
        )
        report.require(input_schema.get("additionalProperties") is False, "input schema must reject unknown fields")
    if output_schema is not None:
        report.require(
            output_schema.get("properties", {}).get("schema_version", {}).get("const")
            == "running-pace-calibration-output.v1",
            "output schema version mismatch",
        )
        report.require(output_schema.get("additionalProperties") is False, "output schema must reject unknown fields")
    if state_schema is not None:
        report.require(
            state_schema.get("properties", {}).get("schema_version", {}).get("const")
            == "running-pace-state.v1",
            "pace-state schema version mismatch",
        )
        report.require(state_schema.get("additionalProperties") is False, "pace-state schema must reject unknown fields")
    if state_template is not None:
        report.require(
            state_template == {
                "schema_version": "running-pace-state.v1",
                "revision": 0,
                "updated_on": None,
                "records": [],
            },
            "pace-state template must be the empty revision-zero state",
        )

    for script_name in ("calibrate.py", "apply_state.py", "audit.py"):
        audit_python(SKILL_ROOT / "scripts" / script_name, report)

    for path in sorted(SKILL_ROOT.rglob("*")):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        text = read_text(path, report)
        relative = path.relative_to(SKILL_ROOT)
        if path.resolve() == Path(__file__).resolve():
            continue
        report.require("[TODO" not in text and "TODO:" not in text, f"placeholder remains in {relative}")
        for label, pattern in PRIVACY_PATTERNS.items():
            report.require(pattern.search(text) is None, f"{label} found in {relative}")
    return report


def audit_result(input_path: Path, result_path: Path) -> AuditReport:
    report = AuditReport("result")
    if is_inside_plugin(input_path) or is_inside_plugin(result_path):
        report.require(False, "runtime input and result must be outside the plugin repository")
        return report
    try:
        data = validate_input(load_json(input_path))
        actual = load_json(result_path)
        expected = evaluate(data)
    except CalibrationInputError as exc:
        report.require(False, f"invalid audit input: {exc}")
        return report
    report.require(isinstance(actual, dict), "result must be a JSON object")
    if not isinstance(actual, dict):
        return report
    report.require(actual == expected, "result does not match deterministic recalculation")
    assessments = actual.get("evidence_summary", {}).get("assessments", [])
    assessed_ids = [item.get("id") for item in assessments if isinstance(item, dict)]
    input_ids = [item["id"] for item in data["evidence"]]
    report.require(sorted(assessed_ids) == sorted(input_ids), "each evidence ID must be assessed exactly once")
    unaffected = actual.get("unaffected_domains", [])
    report.require(data["review_domain"] not in unaffected, "reviewed domain cannot appear in unaffected_domains")
    report.require(len(unaffected) == len(DOMAINS_FOR_AUDIT) - 1, "unaffected_domains must list all other domains")
    handoff = actual.get("generator_handoff", {})
    if handoff.get("ready"):
        prescription = actual.get("training_prescription", {})
        report.require(
            prescription.get("state") in {"VALIDATED", "PROVISIONAL"}
            and prescription.get("resulting_pace_seconds_per_unit") is not None
            and prescription.get("validated_at") is not None,
            "handoff requires an active validated prescription",
        )
        report.require(handoff.get("patch") is not None, "ready handoff requires a patch")
    else:
        report.require(handoff.get("patch") is None, "non-ready handoff must not contain a patch")
    if data["review_domain"] == "conversational":
        serialized = json.dumps(actual, ensure_ascii=False)
        report.require(handoff.get("patch") is None, "conversational result cannot contain numeric handoff")
        report.require("conversational" in serialized, "conversational result must state its control mode")
    return report


DOMAINS_FOR_AUDIT = {
    "short_interval",
    "threshold",
    "pace_10k",
    "pace_hm",
    "rolling",
    "steady",
    "conversational",
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("bundle", help="Audit static skill files")
    result_parser = subparsers.add_parser("result", help="Recompute and audit a runtime result")
    result_parser.add_argument("--input", required=True, type=Path)
    result_parser.add_argument("--result", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 11):
        print(json.dumps({"scope": "runtime", "status": "FAIL", "errors": ["Python 3.11 or newer is required"]}))
        return 2
    args = parse_args(argv or sys.argv[1:])
    if args.command == "bundle":
        report = audit_bundle()
    else:
        report = audit_result(args.input, args.result)
    print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
