import hashlib
import json
import os
import sys
from pathlib import Path

import pytest


SCRIPT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.fspath(SCRIPT_DIR))

import migrate_workspace as migration_module  # noqa: E402
from migrate_workspace import MigrationError, main, migrate_workspace  # noqa: E402


def workspace(tmp_path, *, claude=None, agents=None):
    root = tmp_path / "athlete-workspace"
    (root / "athlete").mkdir(parents=True)
    (root / "athlete" / "profile.md").write_text("immutable profile\n", encoding="utf-8")
    (root / "athlete" / "quirks.md").write_text("immutable quirks\n", encoding="utf-8")
    (root / "plan").mkdir()
    (root / "plan" / "week-1.md").write_text("immutable plan\n", encoding="utf-8")
    (root / "record").mkdir()
    if claude is not None:
        (root / "CLAUDE.md").write_text(claude, encoding="utf-8")
    if agents is not None:
        (root / "AGENTS.md").write_text(agents, encoding="utf-8")
    return root


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protected_digests(root):
    return {
        relative: digest(root / relative)
        for relative in (
            "athlete/profile.md",
            "athlete/quirks.md",
            "plan/week-1.md",
        )
    }


def test_copies_existing_claude_instructions_and_creates_unprobed_state(tmp_path):
    root = workspace(tmp_path, claude="workspace-specific instructions\n")
    before = protected_digests(root)

    result = migrate_workspace(root)

    assert (root / "AGENTS.md").read_text() == "workspace-specific instructions\n"
    state = json.loads((root / "athlete" / "data-sources.json").read_text())
    assert state["routing"]["enabled_providers"] == []
    assert state["routing"]["activity_primary"] is None
    assert not (root / "athlete" / "cache").exists()
    assert protected_digests(root) == before
    assert set(result["created"]) == {
        "AGENTS.md",
        "athlete/data-sources.json",
        "athlete/pace-state.json",
    }


def test_copies_existing_agents_instructions_to_claude(tmp_path):
    root = workspace(tmp_path, agents="shared instructions\n")
    migrate_workspace(root)
    assert (root / "CLAUDE.md").read_text() == "shared instructions\n"


def test_renders_both_files_only_with_explicit_settings(tmp_path):
    root = workspace(tmp_path)
    with pytest.raises(MigrationError, match="both --language and --timezone"):
        migrate_workspace(root)

    migrate_workspace(root, language="Chinese", timezone_name="Asia/Shanghai")
    claude = (root / "CLAUDE.md").read_text()
    assert claude == (root / "AGENTS.md").read_text()
    assert "Chinese" in claude
    assert "Asia/Shanghai" in claude
    assert "{LANG}" not in claude
    assert "{TZ}" not in claude


def test_existing_different_host_files_are_preserved_with_warning(tmp_path):
    root = workspace(tmp_path, claude="claude\n", agents="agents\n")
    result = migrate_workspace(root)
    assert (root / "CLAUDE.md").read_text() == "claude\n"
    assert (root / "AGENTS.md").read_text() == "agents\n"
    assert result["warnings"]


def test_existing_provider_state_is_never_overwritten(tmp_path):
    root = workspace(tmp_path, claude="same\n", agents="same\n")
    state_path = root / "athlete" / "data-sources.json"
    state_path.write_text('{"legacy": true}\n', encoding="utf-8")
    before = digest(state_path)
    migrate_workspace(root)
    assert digest(state_path) == before


def test_existing_pace_state_is_never_overwritten(tmp_path):
    root = workspace(tmp_path, claude="same\n", agents="same\n")
    state_path = root / "athlete" / "pace-state.json"
    state_path.write_text('{"legacy": true}\n', encoding="utf-8")
    before = digest(state_path)
    migrate_workspace(root)
    assert digest(state_path) == before


def test_existing_cache_is_preserved_without_inspection_or_changes(tmp_path):
    root = workspace(tmp_path, claude="same\n", agents="same\n")
    cache = root / "athlete" / "cache"
    cache.mkdir()
    legacy_index = cache / "activity-index.json"
    legacy_index.write_text('{"legacy": true}\n', encoding="utf-8")
    before = digest(legacy_index)

    result = migrate_workspace(root)

    assert digest(legacy_index) == before
    assert "athlete/cache" not in result["created"]


def test_dry_run_writes_nothing(tmp_path):
    root = workspace(tmp_path, claude="same\n")
    result = migrate_workspace(root, dry_run=True)
    assert "AGENTS.md" in result["created"]
    assert not (root / "AGENTS.md").exists()
    assert not (root / "athlete" / "data-sources.json").exists()
    assert not (root / "athlete" / "pace-state.json").exists()
    assert not (root / "athlete" / "cache").exists()


def test_concurrent_file_creation_is_never_overwritten(tmp_path, monkeypatch):
    root = workspace(tmp_path, claude="same\n")
    original_plan = migration_module.plan_migration

    def plan_then_race(*args, **kwargs):
        result = original_plan(*args, **kwargs)
        (root / "AGENTS.md").write_text("created concurrently\n", encoding="utf-8")
        return result

    monkeypatch.setattr(migration_module, "plan_migration", plan_then_race)

    with pytest.raises(MigrationError, match="created concurrently"):
        migrate_workspace(root)
    assert (root / "AGENTS.md").read_text(encoding="utf-8") == "created concurrently\n"
    assert not (root / "athlete" / "data-sources.json").exists()
    assert not (root / "athlete" / "pace-state.json").exists()


def test_requires_existing_profile(tmp_path):
    with pytest.raises(MigrationError, match="requires an existing"):
        migrate_workspace(tmp_path)


def test_cli_reports_actions(tmp_path, capsys):
    root = workspace(tmp_path, claude="same\n")
    assert main([str(root), "--dry-run"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["dry_run"] is True
    assert "AGENTS.md" in result["created"]
