#!/usr/bin/env python3
"""Render the anonymous workout catalog as deterministic Markdown files."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable


SKILL_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = SKILL_ROOT / "references" / "workout-catalog.json"
OUTPUT_DIR = SKILL_ROOT / "references" / "workouts"

SCALING_GUIDANCE = {
    "repeat_count_or_auxiliary_distance": (
        "Change whole repetition count first; adjust warm-up or cool-down distance only "
        "to close the session-distance budget. Preserve rep length, recovery, and purpose."
    ),
    "group_or_repeat_count": (
        "Remove or add a complete group when possible, then adjust repetitions within a "
        "group. Keep group structure and recovery intact."
    ),
    "repeat_count_by_block": (
        "Scale complete repetitions within one block at a time. Preserve the order and "
        "relative emphasis of the blocks."
    ),
    "do_not_scale_test_distance": (
        "Do not change the assessment distance. Adjust only conversational warm-up and "
        "cool-down distance, or select another session."
    ),
    "proportional_blocks": (
        "Scale the major distance blocks proportionally while preserving their order and "
        "the workout's progression."
    ),
    "total_distance_only": (
        "Change only the total conversational distance. This template has no prescribed "
        "quality block to enlarge."
    ),
    "whole_set_or_auxiliary_distance": (
        "Change a complete set before changing conversational warm-up or cool-down distance. "
        "Do not split the set's internal sequence."
    ),
    "paired_repeats_by_distance": (
        "Scale complete paired repetitions, beginning with the longest or most demanding "
        "pair. Preserve each pair's internal order."
    ),
    "single_pair_duration": (
        "Adjust the duration or distance of both halves of the pair together. Preserve the "
        "over/under relationship and continuous execution."
    ),
    "preserve_progression": (
        "Scale block distances while preserving the easy-to-faster progression and the "
        "final intensity ceiling."
    ),
    "preserve_pyramid_shape": (
        "Preserve the ascending and descending pyramid. Scale by removing or adding matched "
        "outer steps, or select another pyramid variant."
    ),
    "preserve_race_blocks": (
        "Preserve the order and purpose of the specific blocks. Adjust conversational "
        "distance first; reduce complete specific blocks only when required."
    ),
    "paired_repeat_count": (
        "Change the number of complete fast/float or off/on pairs. Do not scale only one half "
        "of a pair."
    ),
    "taper_volume_context": (
        "Keep the familiar sharpening stimulus short and unchanged when possible. Scale "
        "surrounding conversational distance to fit taper volume."
    ),
    "work_segment_or_auxiliary_distance": (
        "Change complete work segments first, then adjust conversational warm-up or "
        "cool-down distance. Preserve recoveries and segment order."
    ),
    "work_segment_duration": (
        "Shorten or lengthen the work segment without changing its intended effort. Do not "
        "increase work duration and pace together."
    ),
    "continuous_work_duration": (
        "Change the duration or distance of the single continuous work block. Preserve its "
        "continuous character and intended effort."
    ),
    "preserve_ladder_shape": (
        "Preserve the ladder's ordering and relative segment lengths. Scale matched steps or "
        "select a smaller ladder rather than distorting one segment."
    ),
}

ANCHOR_LABELS = {
    "pace_3k": "current 3K pace anchor",
    "pace_5k": "current 5K pace anchor",
    "pace_10k": "current 10K pace anchor",
    "pace_lt": "current lactate-threshold pace anchor",
    "pace_hm": "current half-marathon pace anchor",
    "critical_speed": "current critical-speed anchor",
}

DISTANCE_CLASS_LABELS = {
    "low": "low-intensity distance",
    "structured_non_quality": "structured non-quality distance",
    "quality": "quality distance",
}

_USER_ROOT_PATTERN = "(?:" + "|".join(
    re.escape(value) for value in ("/" + "Users" + "/", "/" + "home" + "/")
) + r"|[A-Za-z]:\\\\)"

PRIVACY_PATTERNS = {
    "absolute local path": re.compile(_USER_ROOT_PATTERN),
    "calendar date": re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b"),
    "absolute pace sample": re.compile(
        r"\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:/|per\s+)(?:km|mi|mile)s?\b",
        re.IGNORECASE,
    ),
    "legacy workout identifier": re.compile(r"\bCP-W\d+\b", re.IGNORECASE),
    "calendar or image artifact": re.compile(r"\.(?:ics|heic|jpe?g|png)\b", re.IGNORECASE),
}


def load_catalog() -> dict[str, Any]:
    with CATALOG_PATH.open(encoding="utf-8") as handle:
        catalog = json.load(handle)
    if catalog.get("privacy_class") != "anonymous_static_reference":
        raise ValueError("Catalog must be marked anonymous_static_reference")
    return catalog


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    return slug or "workout"


def build_filenames(catalog: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    template_names: dict[str, str] = {}
    alias_names: dict[str, str] = {}
    used: set[str] = set()

    def unique(stem: str, fallback: str) -> str:
        candidate = f"{stem}.md"
        if candidate not in used:
            used.add(candidate)
            return candidate
        candidate = f"{stem}--{slugify(fallback)}.md"
        suffix = 2
        while candidate in used:
            candidate = f"{stem}--{slugify(fallback)}-{suffix}.md"
            suffix += 1
        used.add(candidate)
        return candidate

    templates = {item["id"]: item for item in catalog["templates"]}
    for template in catalog["templates"]:
        stem = f"{slugify(template['name'])}--{slugify(template['variant'])}"
        template_names[template["id"]] = unique(stem, template["id"])

    for alias in catalog.get("aliases", []):
        target = templates[alias["target"]]
        context = alias.get("context_tag", "alias")
        stem = (
            f"{slugify(target['name'])}--{slugify(target['variant'])}--"
            f"{slugify(context)}-alias"
        )
        alias_names[alias["id"]] = unique(stem, alias["id"])

    return template_names, alias_names


def format_distance(distance_m: int) -> str:
    km = distance_m / 1000
    km_text = f"{km:.3f}".rstrip("0").rstrip(".")
    return f"{km_text} km ({distance_m:,} m)"


def format_duration(duration_s: int) -> str:
    minutes, seconds = divmod(duration_s, 60)
    if minutes and seconds:
        return f"{minutes} min {seconds} sec"
    if minutes:
        return f"{minutes} min"
    return f"{seconds} sec"


def yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def pace_label(code: str) -> str:
    if code == "CONVERSATIONAL":
        return "conversational pace"
    if code == "RECOVERY":
        return "`RECOVERY` (conversational pace or slower)"
    return f"`{code}`"


def recovery_text(step: dict[str, Any]) -> str:
    mode = str(step.get("mode", "recovery")).replace("_", " ")
    duration = format_duration(int(step["duration_s"]))
    accounting = (
        "counts toward session distance"
        if step.get("counts_toward_distance")
        else "does not count toward session distance"
    )
    return f"Recover for {duration} by {mode}; {accounting}."


def step_summary(step: dict[str, Any]) -> str:
    step_type = step["type"]
    if step_type == "run":
        label = step.get("label", "Run")
        distance = format_distance(int(step["distance_m"]))
        pace = pace_label(step["pace_code"])
        distance_class = DISTANCE_CLASS_LABELS[step["distance_class"]]
        return f"**{label}:** Run {distance} at {pace}; {distance_class}."
    if step_type == "recovery":
        return recovery_text(step)
    if step_type == "repeat":
        label = step.get("label", "Repeat block")
        return f"**{label}:** Repeat the following sequence **{step['count']} times**."
    if step_type == "sequence":
        label = step.get("label")
        return f"**{label}:** Complete the following in order." if label else "Complete the following in order."
    if step_type == "stride":
        pace = pace_label(step["pace_code"])
        accounting = str(step["distance_accounting"]).replace("_", " ")
        return (
            f"Complete **{step['count']} strides of {format_duration(int(step['duration_s']))}** "
            f"at {pace}; distance accounting: {accounting}."
        )
    raise ValueError(f"Unsupported step type: {step_type}")


def render_step(step: dict[str, Any], indent: int, marker: str) -> list[str]:
    prefix = " " * indent + marker + " "
    lines = [prefix + step_summary(step)]
    child_indent = indent + (3 if marker[0].isdigit() else 2)
    step_type = step["type"]

    if step_type == "run" and step.get("embedded"):
        lines.append(" " * child_indent + "- Embedded within this run (already included in its distance):")
        for child in step["embedded"]:
            lines.extend(render_step(child, child_indent + 2, "-"))
    elif step_type in {"repeat", "sequence"}:
        for child in step["body"]:
            lines.extend(render_step(child, child_indent, "-"))
        if step.get("between_repeats"):
            text = step_summary(step["between_repeats"])
            lines.append(" " * child_indent + f"- **Between repeats:** {text}")
        if step.get("after_block"):
            text = step_summary(step["after_block"])
            lines.append(" " * child_indent + f"- **After the block:** {text}")
    return lines


def collect_pace_codes(value: Any) -> set[str]:
    codes: set[str] = set()
    if isinstance(value, dict):
        if "pace_code" in value:
            codes.add(value["pace_code"])
        for child in value.values():
            codes.update(collect_pace_codes(child))
    elif isinstance(value, list):
        for child in value:
            codes.update(collect_pace_codes(child))
    return codes


def calculate_distance(value: Any) -> tuple[int, int, int]:
    """Return total, structured, and quality metres represented by an AST node."""
    if isinstance(value, list):
        totals = [calculate_distance(item) for item in value]
        return tuple(sum(parts) for parts in zip(*totals)) if totals else (0, 0, 0)
    if not isinstance(value, dict):
        return (0, 0, 0)

    step_type = value.get("type")
    if step_type == "run":
        distance = int(value["distance_m"])
        distance_class = value["distance_class"]
        structured = distance if distance_class != "low" else 0
        quality = distance if distance_class == "quality" else 0
        return (distance, structured, quality)
    if step_type == "recovery":
        if value.get("counts_toward_distance"):
            distance = int(value.get("distance_m", 0))
            return (distance, 0, 0)
        return (0, 0, 0)
    if step_type == "stride":
        if value.get("distance_accounting") == "included_in_parent":
            return (0, 0, 0)
        distance = int(value.get("distance_m", 0)) * int(value.get("count", 1))
        return (distance, distance, distance)
    if step_type == "sequence":
        return calculate_distance(value["body"])
    if step_type == "repeat":
        body = calculate_distance(value["body"])
        return tuple(part * int(value["count"]) for part in body)
    raise ValueError(f"Unsupported AST node for distance calculation: {step_type}")


def validate_catalog(catalog: dict[str, Any]) -> None:
    templates = catalog.get("templates", [])
    aliases = catalog.get("aliases", [])
    if len(templates) != catalog.get("template_count"):
        raise ValueError("template_count does not match templates")
    if len(aliases) != catalog.get("alias_count"):
        raise ValueError("alias_count does not match aliases")
    ids = [template["id"] for template in templates]
    if len(ids) != len(set(ids)):
        raise ValueError("Template IDs are not unique")
    template_ids = set(ids)
    for alias in aliases:
        if alias["target"] not in template_ids:
            raise ValueError(f"Alias target does not exist: {alias['target']}")
    for template in templates:
        if template["scaling_mode"] not in SCALING_GUIDANCE:
            raise ValueError(f"Unknown scaling mode in {template['id']}: {template['scaling_mode']}")
        actual = calculate_distance(template["steps"])
        expected = template["distance"]
        declared = (
            expected["expected_total_m"],
            expected["expected_structured_m"],
            expected["expected_quality_m"],
        )
        if actual != declared:
            raise ValueError(
                f"Distance closure failed for {template['id']}: actual {actual}, declared {declared}"
            )


def render_template_sections(template: dict[str, Any]) -> list[str]:
    distance = template["distance"]
    anchors = template.get("preferred_numeric_anchors", [])
    anchor_text = ", ".join(ANCHOR_LABELS.get(item, f"`{item}`") for item in anchors) or "None"
    pace_codes = sorted(collect_pace_codes(template["steps"]), key=lambda code: (code != "CONVERSATIONAL", code))
    pace_text = ", ".join(pace_label(code) for code in pace_codes)
    controls = ", ".join(item.replace("_", " ") for item in template.get("execution_controls", [])) or "None"
    phases = ", ".join(template.get("phase_fit", [])) or "None specified"
    efforts = ", ".join(template.get("effort_fit", [])) or "None specified"
    status_note = (
        "Default-library template."
        if template["selection_status"] == "active"
        else "Candidate template; do not select unless the plan rules explicitly allow candidates."
    )

    lines = [
        "## Metadata",
        "",
        f"- Name: {template['name']}",
        f"- Variant: {template['variant']}",
        f"- Template ID: `{template['id']}`",
        f"- Selection status: `{template['selection_status']}` — {status_note}",
        f"- Role: `{template['role']}`",
        f"- Category: `{template['category']}`",
        f"- Dose family: `{template['dose_family']}`",
        f"- Difficulty: `{template['difficulty']}`",
        f"- Phase fit: {phases}",
        f"- Effort fit: {efforts}",
        f"- Counts as a hard session: {yes_no(template['counts_as_hard_session'])}",
        f"- Additional quality stimulus: {yes_no(template['additional_quality_stimulus'])}",
        f"- Taper only: {yes_no(template['taper_only'])}",
        f"- Taper eligible: {yes_no(template['taper_eligible'])}",
        f"- Execution controls: {controls}",
        "",
        "## Distance accounting",
        "",
        f"- Total distance: **{format_distance(distance['expected_total_m'])}**",
        f"- Structured distance: **{format_distance(distance['expected_structured_m'])}**",
        f"- Quality distance: **{format_distance(distance['expected_quality_m'])}**",
        f"- Closure status: `{distance['closure_status']}`",
        "",
        "Walking or standing recoveries marked as not counting toward distance are excluded from these totals.",
        "",
        "## Pace and execution",
        "",
        f"- Preferred optional numeric anchors: {anchor_text}",
        f"- Numeric pace anchor required: {yes_no(template['numeric_pace_required'])}",
        f"- RPE/form fallback available: {yes_no(template['rpe_fallback'])}",
        f"- Pace codes used: {pace_text}",
        "",
        "Resolve every non-conversational code through [the pace rules](../pace-rules.md). "
        "If a valid current anchor is unavailable, use the stated RPE/form fallback or select "
        "another workout; never invent an absolute pace.",
        "",
        "## Workout steps",
        "",
    ]
    for index, step in enumerate(template["steps"], start=1):
        lines.extend(render_step(step, 0, f"{index}."))
    lines.extend(
        [
            "",
            "## Scaling",
            "",
            f"- Mode: `{template['scaling_mode']}`",
            f"- Method: {SCALING_GUIDANCE[template['scaling_mode']]}",
            "- Guardrail: Change one load axis at a time and keep the resulting session inside "
            "the plan's work-dose, weekly-distance, single-session, and recovery limits.",
            "",
        ]
    )
    return lines


def render_template(template: dict[str, Any]) -> str:
    title = f"{template['name']} — {template['variant']}"
    lines = [
        "<!-- Generated by scripts/render_catalog.py. Do not edit by hand. -->",
        "",
        f"# {title}",
        "",
        "An anonymous, reusable workout definition. Distances describe this library variant, "
        "not an athlete prescription.",
        "",
    ]
    lines.extend(render_template_sections(template))
    return "\n".join(lines)


def render_alias(
    alias: dict[str, Any],
    target: dict[str, Any],
    target_filename: str,
) -> str:
    context = alias.get("context_tag", "alias")
    title = f"{target['name']} — {target['variant']} — {context.title()} Alias"
    lines = [
        "<!-- Generated by scripts/render_catalog.py. Do not edit by hand. -->",
        "",
        f"# {title}",
        "",
        "This is a context alias, not a separate workout stimulus. It inherits the complete "
        "target definition below.",
        "",
        "## Alias mapping",
        "",
        f"- Alias ID: `{alias['id']}`",
        f"- Context tag: `{context}`",
        f"- Separately selectable: {yes_no(alias.get('selectable', False))}",
        f"- Target: [{target['name']} — {target['variant']}]({target_filename})",
        "",
        "Use this alias only when the surrounding plan assigns the target workout to this "
        "context. Do not count it as another library template.",
        "",
        "## Inherited definition",
        "",
    ]
    lines.extend(render_template_sections(target))
    return "\n".join(lines)


def privacy_check(documents: Iterable[tuple[str, str]]) -> None:
    failures: list[str] = []
    for filename, content in documents:
        for label, pattern in PRIVACY_PATTERNS.items():
            if pattern.search(content):
                failures.append(f"{filename}: prohibited {label}")
    if failures:
        raise ValueError("Privacy scan failed:\n" + "\n".join(failures))


def build_documents(catalog: dict[str, Any]) -> dict[str, str]:
    template_filenames, alias_filenames = build_filenames(catalog)
    templates = {template["id"]: template for template in catalog["templates"]}
    documents: dict[str, str] = {}
    for template in catalog["templates"]:
        filename = template_filenames[template["id"]]
        documents[filename] = render_template(template)
    for alias in catalog.get("aliases", []):
        target = templates[alias["target"]]
        filename = alias_filenames[alias["id"]]
        documents[filename] = render_alias(
            alias,
            target,
            template_filenames[target["id"]],
        )
    expected_count = catalog["template_count"] + catalog["alias_count"]
    if len(documents) != expected_count:
        raise ValueError(f"Expected {expected_count} documents, built {len(documents)}")
    privacy_check(documents.items())
    return dict(sorted(documents.items()))


def write_documents(documents: dict[str, str]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    expected = set(documents)
    for stale in OUTPUT_DIR.glob("*.md"):
        if stale.name not in expected:
            stale.unlink()
    for filename, content in documents.items():
        (OUTPUT_DIR / filename).write_text(content.rstrip() + "\n", encoding="utf-8")


def verify_written(documents: dict[str, str]) -> None:
    files = sorted(OUTPUT_DIR.glob("*.md"))
    expected_names = set(documents)
    actual_names = {path.name for path in files}
    if actual_names != expected_names:
        missing = sorted(expected_names - actual_names)
        extra = sorted(actual_names - expected_names)
        raise ValueError(f"Rendered file set mismatch; missing={missing}, extra={extra}")
    on_disk = [(path.name, path.read_text(encoding="utf-8")) for path in files]
    privacy_check(on_disk)
    for filename, expected in documents.items():
        actual = (OUTPUT_DIR / filename).read_text(encoding="utf-8")
        if actual != expected.rstrip() + "\n":
            raise ValueError(f"Non-deterministic or incomplete output: {filename}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate that existing Markdown exactly matches deterministic output without writing.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        catalog = load_catalog()
        validate_catalog(catalog)
        documents = build_documents(catalog)
        if not args.check:
            write_documents(documents)
        verify_written(documents)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(
        "PASS: rendered and verified "
        f"{catalog['template_count']} templates + {catalog['alias_count']} alias "
        f"({len(documents)} Markdown files); distance closure and privacy checks passed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
