"""Kickoff ignores the files Hive writes on its own, so /plan is not blocked (#362)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "hive" / "lib" / "runtime_gitignore.py"


def _run(project: Path) -> str:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"HIVE_ROOT", "HIVE_STATE_DIR", "CONFIG_FILE"} and not k.startswith("GIT_")
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=project, env=env, check=True,
        capture_output=True, text=True,
    ).stdout


def _ignored(project: Path, rel: str) -> bool:
    return subprocess.run(["git", "check-ignore", "-q", rel], cwd=project).returncode == 0


def test_runtime_files_are_ignored_and_plans_are_not(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    _run(tmp_path)
    for rel in (
        ".pHive/interrupts/a.yaml",
        ".pHive/session-effort.txt",
        ".pHive/agent-complete/x/complete.json",
        ".pHive/metrics/events/gate-lift-1.jsonl",
        ".pHive/metrics/.skill-markers/session.jsonl",
        ".pHive/runs/r1/.signing_key",
        ".pHive/dag-outputs/o.yaml",
        ".hive-task-status.json",
    ):
        assert _ignored(tmp_path, rel), rel
    for rel in (
        "hive.config.yaml",
        ".pHive/project-profile.yaml",
        ".pHive/CONTEXT.md",
        ".pHive/epics/e/epic.yaml",
        ".pHive/episodes/e/s/test.yaml",
        ".pHive/cycle-state/e.yaml",
    ):
        assert not _ignored(tmp_path, rel), rel


def test_keeps_what_is_there_and_changes_nothing_the_second_time(tmp_path):
    ignore = tmp_path / ".gitignore"
    ignore.write_text("node_modules/\n.pHive/interrupts/")  # no final newline
    assert "updated" in _run(tmp_path).lower()
    first = ignore.read_text()
    assert first.startswith("node_modules/\n.pHive/interrupts/\n")
    assert first.count(".pHive/interrupts/") == 1
    assert "already" in _run(tmp_path).lower()
    assert ignore.read_text() == first


def test_follows_a_relocated_state_dir(tmp_path):
    (tmp_path / "hive.config.yaml").write_text("paths:\n  state_dir: work/hive\n")
    _run(tmp_path)
    lines = (tmp_path / ".gitignore").read_text().splitlines()
    assert "/work/hive/interrupts/" in lines
    assert not any(".pHive/" in line for line in lines)


def test_state_dir_that_is_the_project_does_not_hide_source_folders(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "hive.config.yaml").write_text("paths:\n  state_dir: .\n")
    _run(tmp_path)
    assert _ignored(tmp_path, "runs/r1/state.yaml")
    assert not _ignored(tmp_path, "src/runs/main.py")
    assert not _ignored(tmp_path, "src/interrupts/handler.c")


def test_state_dir_with_pattern_characters_is_taken_literally(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "hive.config.yaml").write_text('paths:\n  state_dir: "work/[hive]*"\n')
    _run(tmp_path)
    assert _ignored(tmp_path, "work/[hive]*/interrupts/a.yaml")
    assert not _ignored(tmp_path, "work/hive/interrupts/a.yaml")


def test_keeps_windows_line_endings(tmp_path):
    ignore = tmp_path / ".gitignore"
    ignore.write_bytes(b"node_modules/\r\ndist/\r\n")
    _run(tmp_path)
    data = ignore.read_bytes()
    assert data.startswith(b"node_modules/\r\ndist/\r\n\r\n")
    assert data.count(b"\n") == data.count(b"\r\n")
    _run(tmp_path)
    assert ignore.read_bytes() == data


def test_file_that_is_not_utf8_is_kept_byte_for_byte(tmp_path):
    ignore = tmp_path / ".gitignore"
    ignore.write_bytes(b"caf\xe9/\n")
    _run(tmp_path)
    assert ignore.read_bytes().startswith(b"caf\xe9/\n")
    assert b"/.pHive/interrupts/" in ignore.read_bytes()


def test_state_dir_outside_the_project_is_left_out(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "hive.config.yaml").write_text(f"paths:\n  state_dir: {tmp_path}/elsewhere\n")
    _run(project)
    assert "elsewhere" not in (project / ".gitignore").read_text()
    assert ".hive-task-status.json" in (project / ".gitignore").read_text()


def test_kickoff_runs_it_and_says_to_commit_before_plan():
    protocol = (REPO_ROOT / "hive/references/kickoff-protocol.md").read_text()
    skill = (REPO_ROOT / "skills/kickoff/SKILL.md").read_text()
    assert protocol.count("runtime_gitignore.py") >= 2  # brownfield and greenfield
    assert protocol.count("Commit these files before you run `/plugin-hive:plan`") >= 2
    assert "runtime_gitignore.py" in skill and "before" in skill
