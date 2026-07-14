#!/usr/bin/env python3
"""Safely add dual-host/provider/pace infrastructure to an athlete workspace."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


class MigrationError(ValueError):
    pass


PLUGIN_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_DIR = PLUGIN_ROOT / "coach-init" / "templates"
INSTRUCTION_TEMPLATE = TEMPLATE_DIR / "workspace-agent-md.md"
STATE_TEMPLATE = TEMPLATE_DIR / "data-sources-template.json"
PACE_STATE_TEMPLATE = (
    PLUGIN_ROOT
    / "recalibrate-running-paces"
    / "references"
    / "pace-state-template.json"
)


def _atomic_create(path, content):
    """Publish a fully written new file without ever replacing a path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            # The hard-link publication is atomic and fails if another process
            # created the destination after the migration plan was built.
            os.link(temporary, path)
        except FileExistsError as exc:
            raise MigrationError(
                f"refusing to overwrite file created concurrently: {path}"
            ) from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _render_instructions(language, timezone_name):
    if not language or not timezone_name:
        raise MigrationError(
            "both --language and --timezone are required when neither host instruction file exists"
        )
    content = INSTRUCTION_TEMPLATE.read_text(encoding="utf-8")
    content = content.replace("{LANG}", language).replace("{TZ}", timezone_name)
    if "{LANG}" in content or "{TZ}" in content:
        raise MigrationError("workspace instruction template still contains unresolved settings")
    return content


def plan_migration(workspace, *, language=None, timezone_name=None):
    """Return non-destructive filesystem actions for a legacy workspace."""
    workspace = Path(workspace).expanduser().resolve()
    profile = workspace / "athlete" / "profile.md"
    if not profile.is_file():
        raise MigrationError(
            "infra migration requires an existing athlete/profile.md; use normal coach-init for a new workspace"
        )

    claude = workspace / "CLAUDE.md"
    agents = workspace / "AGENTS.md"
    state = workspace / "athlete" / "data-sources.json"
    pace_state = workspace / "athlete" / "pace-state.json"
    actions = []
    warnings = []

    if claude.is_file() and agents.is_file():
        if claude.read_bytes() != agents.read_bytes():
            warnings.append(
                "CLAUDE.md and AGENTS.md differ; both were preserved for explicit user review"
            )
    elif claude.is_file():
        actions.append(("write", agents, claude.read_text(encoding="utf-8")))
    elif agents.is_file():
        actions.append(("write", claude, agents.read_text(encoding="utf-8")))
    else:
        rendered = _render_instructions(language, timezone_name)
        actions.append(("write", claude, rendered))
        actions.append(("write", agents, rendered))

    if not state.exists():
        state_content = STATE_TEMPLATE.read_text(encoding="utf-8")
        json.loads(state_content)
        actions.append(("write", state, state_content))
    elif not state.is_file():
        raise MigrationError("athlete/data-sources.json exists but is not a regular file")

    if not pace_state.exists():
        pace_state_content = PACE_STATE_TEMPLATE.read_text(encoding="utf-8")
        json.loads(pace_state_content)
        actions.append(("write", pace_state, pace_state_content))
    elif not pace_state.is_file():
        raise MigrationError("athlete/pace-state.json exists but is not a regular file")

    return workspace, actions, warnings


def migrate_workspace(
    workspace, *, language=None, timezone_name=None, dry_run=False
):
    workspace, actions, warnings = plan_migration(
        workspace, language=language, timezone_name=timezone_name
    )
    completed = []
    if not dry_run:
        for operation, path, content in actions:
            _atomic_create(path, content)
            completed.append(str(path.relative_to(workspace)))
    else:
        completed = [str(path.relative_to(workspace)) for _, path, _ in actions]
    return {
        "workspace": str(workspace),
        "dry_run": dry_run,
        "created": completed,
        "preserved": [
            "athlete/profile.md",
            "athlete/quirks.md",
            "plan/",
            "record/",
        ],
        "warnings": warnings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="existing athlete workspace")
    parser.add_argument("--language", help="workspace response language")
    parser.add_argument("--timezone", dest="timezone_name", help="workspace timezone")
    parser.add_argument("--dry-run", action="store_true", help="show changes without writing")
    args = parser.parse_args(argv)

    try:
        result = migrate_workspace(
            args.workspace,
            language=args.language,
            timezone_name=args.timezone_name,
            dry_run=args.dry_run,
        )
    except (MigrationError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
