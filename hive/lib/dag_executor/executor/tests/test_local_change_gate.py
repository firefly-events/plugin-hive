"""The /execute gates must fail when a local agent did nothing (#361).

Runs the shipped development graphs in local mode with a stand-in ``claude``
that claims every declared output. The agent's report is always perfect; only
the repository differs between the cases.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from hive.lib.dag_executor.executor.errors import GateFailedError
from hive.lib.dag_executor.graph import load_workflow
from hive.lib.dag_executor.run import run

PLUGIN_ROOT = Path(__file__).resolve().parents[5]
WORKFLOWS = PLUGIN_ROOT / "hive" / "workflows"

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, re, subprocess, sys
prompt = sys.stdin.read()
step = re.search(r"step_id: (\\S+)", prompt).group(1)
spec = json.load(open(os.environ["FAKE_CLAUDE_SPEC"]))
with open(spec["log"], "a") as fh:
    fh.write(step + "\\n")
action = spec["actions"].get(step)
if action == "write":
    open("feature.py", "a").write("x = 1\\n")
elif action == "sibling":
    open("../shared.py", "a").write("x = 1\\n")
elif action == "state":
    os.makedirs(".pHive/episodes", exist_ok=True)
    open(".pHive/episodes/note.yaml", "a").write("status: completed\\n")
    open(".hive-task-status.json", "w").write("{}")
elif action == "commit":
    open("feature.py", "a").write("x = 1\\n")
    subprocess.run(["git", "add", "feature.py"], check=True)
    subprocess.run(["git", "commit", "-qm", "work"], check=True)
print(json.dumps(spec["outputs"].get(step, {})))
"""


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def project(tmp_path, monkeypatch):
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        if key != "GIT_CONFIG_GLOBAL":
            monkeypatch.delenv(key)
    repo = tmp_path / "project"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "user.email", "t@example.invalid")
    (repo / "README.md").write_text("hello\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "start")

    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "claude"
    fake.write_text(FAKE_CLAUDE)
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    # The driver runs somewhere else; the agents must work in repo_root.
    driver = tmp_path / "driver"
    driver.mkdir()
    monkeypatch.chdir(driver)
    return repo


def _execute(tmp_path, monkeypatch, repo, methodology, actions):
    workflow = WORKFLOWS / f"development.{methodology}.workflow.yaml"
    fixed = {
        "needs_backend": True,
        "needs_frontend": False,
        "review_verdict": "passed",
        "test_artifacts": "test/ghost.test.js",
    }
    outputs = {}
    for step in yaml.safe_load(workflow.read_text())["steps"]:
        names = [o["name"] for o in step.get("outputs") or []]
        outputs[step["id"]] = {
            n: fixed.get(n, "done - committed in abc1234") for n in names
        }
        # An agent's own word about the repository must not be believed.
        outputs[step["id"]]["tree_changed"] = True
    log = tmp_path / "calls.log"
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps({"log": str(log), "actions": actions, "outputs": outputs})
    )
    monkeypatch.setenv("FAKE_CLAUDE_SPEC", str(spec))
    try:
        return run(
            workflow,
            binding="local",
            repo_root=repo,
            context={
                "story_spec": {"id": "s1", "title": "t", "complexity": "low"},
                "epic_id": "e1",
            },
        )
    finally:
        calls = log.read_text().split()
        monkeypatch.setattr(pytest, "_hive_calls", calls, raising=False)


GATES = {"classic": "gate-code", "tdd": "gate-tests", "bdd": "gate-review"}
IMPLEMENT = {"classic": "backend-implement", "tdd": "implement", "bdd": "implement"}


@pytest.mark.parametrize("methodology", sorted(GATES))
def test_agent_that_writes_nothing_fails_the_gate(
    tmp_path, monkeypatch, project, methodology
):
    with pytest.raises(GateFailedError, match="changed no file and made no commit") as e:
        _execute(tmp_path, monkeypatch, project, methodology, {})
    assert GATES[methodology] in str(e.value)
    assert "integrate" not in pytest._hive_calls


@pytest.mark.parametrize("methodology", sorted(GATES))
@pytest.mark.parametrize("action", ["write", "commit"])
def test_agent_that_did_the_work_passes(
    tmp_path, monkeypatch, project, methodology, action
):
    result = _execute(
        tmp_path, monkeypatch, project, methodology, {IMPLEMENT[methodology]: action}
    )
    assert result[GATES[methodology]].outputs["gate_passed"] is True
    assert "integrate" in pytest._hive_calls


def test_hive_bookkeeping_is_not_work(tmp_path, monkeypatch, project):
    with pytest.raises(GateFailedError, match="changed no file"):
        _execute(
            tmp_path, monkeypatch, project, "classic", {"backend-implement": "state"}
        )


def test_files_left_uncommitted_before_the_run_do_not_count(
    tmp_path, monkeypatch, project
):
    (project / "README.md").write_text("edited before the run\n")
    (project / "notes.txt").write_text("also here before\n")
    with pytest.raises(GateFailedError, match="changed no file"):
        _execute(tmp_path, monkeypatch, project, "classic", {})


def test_editing_an_already_edited_file_counts(tmp_path, monkeypatch, project):
    (project / "feature.py").write_text("# untracked before the run\n")
    _execute(tmp_path, monkeypatch, project, "classic", {"backend-implement": "write"})


def test_earlier_steps_do_not_vouch_for_the_implementer(tmp_path, monkeypatch, project):
    """TDD writes test files before implementing; those are not the implementation."""
    with pytest.raises(GateFailedError, match="changed no file"):
        _execute(tmp_path, monkeypatch, project, "tdd", {"test-spec": "write"})


def test_monorepo_work_outside_the_project_folder_counts(tmp_path, monkeypatch, project):
    package = project / "packages" / "my app"
    package.mkdir(parents=True)
    (package / "main.py").write_text("")
    _git(project, "add", "-A")
    _git(project, "commit", "-qm", "package")
    _execute(tmp_path, monkeypatch, package, "classic", {"backend-implement": "sibling"})
    with pytest.raises(GateFailedError, match="changed no file"):
        _execute(tmp_path, monkeypatch, package, "classic", {"backend-implement": "state"})


def test_folder_without_git_fails_closed(tmp_path, monkeypatch, project):
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    with pytest.raises(GateFailedError, match="Git repository"):
        _execute(tmp_path, monkeypatch, plain, "classic", {"backend-implement": "write"})


def test_graphs_declare_the_evidence_input():
    for methodology, gate in GATES.items():
        graph = load_workflow(WORKFLOWS / f"development.{methodology}.workflow.yaml")
        bound = [b for b in graph.nodes[gate].inputs if b.output_name == "tree_changed"]
        assert bound and all(b.optional for b in bound)


def test_multica_agents_are_not_asked_for_the_evidence():
    """Only the local runner sets it; a Multica brief must not demand it."""
    from hive.lib.dag_executor.executor.handlers.agent import _SPAWN_METADATA_OUTPUTS

    assert "tree_changed" in _SPAWN_METADATA_OUTPUTS
