"""The /execute gates must fail when a local agent did nothing (#361).

Runs the shipped development graphs in local mode with a stand-in ``claude``
that claims every declared output. The agent's report is always perfect; only
the repository differs between the cases.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from hive.lib.dag_executor.executor.errors import GateFailedError
from hive.lib.dag_executor.graph import load_workflow
from hive.lib.dag_executor.run import run

PLUGIN_ROOT = Path(__file__).resolve().parents[5]
WORKFLOWS = PLUGIN_ROOT / "hive" / "workflows"

FAKE_CLAUDE = f"#!{sys.executable} -IS\n" + """
import json, os, re, subprocess, sys
prompt = sys.stdin.read()
step = re.search(r"step_id: (\\S+)", prompt).group(1)
spec = json.load(open(os.environ["FAKE_CLAUDE_SPEC"]))
with open(spec["log"], "a") as fh:
    fh.write(step + "\\n")
action = spec["actions"].get(step)
if step in spec["prompts"]:
    open(spec["prompts"][step], "w").write(prompt)
if action == "write":
    open("feature.py", "a").write("x = 1\\n")
elif action == "sibling":
    open("../shared.py", "a").write("x = 1\\n")
elif action == "state":
    os.makedirs(".pHive/episodes", exist_ok=True)
    open(".pHive/episodes/note.yaml", "a").write("status: completed\\n")
    open(".hive-task-status.json", "w").write("{}")
elif action == "ignored":
    os.makedirs("build", exist_ok=True)
    open("build/out.js", "w").write("x")
elif action == "other-worktree":
    open("../other/feature.py", "a").write("x = 1\\n")
    subprocess.run(["git", "-C", "../other", "add", "-A"], check=True)
    subprocess.run(["git", "-C", "../other", "commit", "-qm", "work"], check=True)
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


def _execute(
    tmp_path, monkeypatch, repo, methodology, actions,
    *, frontend=False, says=None, story=None,
):
    """``says`` adds keys to a step's report; ``story`` adds fields to the story."""
    workflow = WORKFLOWS / f"development.{methodology}.workflow.yaml"
    fixed = {
        "needs_backend": True,
        "needs_frontend": frontend,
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
        outputs[step["id"]].update((says or {}).get(step["id"], {}))
    log = tmp_path / "calls.log"
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps(
            {
                "log": str(log),
                "actions": actions,
                "outputs": outputs,
                "prompts": {IMPLEMENT[methodology]: str(tmp_path / "prompt.txt")},
            }
        )
    )
    monkeypatch.setenv("FAKE_CLAUDE_SPEC", str(spec))
    try:
        return run(
            workflow,
            binding="local",
            repo_root=repo,
            context={
                "story_spec": {"id": "s1", "title": "t", "complexity": "low", **(story or {})},
                "epic_id": "e1",
            },
        )
    finally:
        calls = log.read_text().split() if log.exists() else []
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


BOTH = {"backend-implement": "write", "frontend-implement": "commit"}


def test_every_implement_step_that_ran_must_have_changed_something(
    tmp_path, monkeypatch, project
):
    """A working backend agent does not vouch for a silent frontend agent."""
    _execute(tmp_path, monkeypatch, project, "classic", BOTH, frontend=True)
    for idle in BOTH:
        actions = {k: v for k, v in BOTH.items() if k != idle}
        with pytest.raises(GateFailedError, match=f"'{idle}' changed no file"):
            _execute(tmp_path, monkeypatch, project, "classic", actions, frontend=True)


def test_a_step_may_say_it_has_nothing_to_do_and_the_reason_is_shown(
    tmp_path, monkeypatch, project, caplog
):
    reason = "the page already shows this field"
    says = {"frontend-implement": {"nothing_to_do": reason}}
    actions = {"backend-implement": "write"}
    result = _execute(
        tmp_path, monkeypatch, project, "classic", actions, frontend=True, says=says
    )
    assert result["gate-code"].outputs["no_change_reasons"] == {"frontend-implement": reason}
    assert reason in caplog.text
    assert "nothing_to_do" in (tmp_path / "prompt.txt").read_text()


@pytest.mark.parametrize("value", ["", "  ", True, None, ["x"]])
def test_nothing_to_do_needs_a_reason(tmp_path, monkeypatch, project, value):
    says = {"frontend-implement": {"nothing_to_do": value}}
    with pytest.raises(GateFailedError, match="'frontend-implement' changed no file"):
        _execute(
            tmp_path, monkeypatch, project, "classic", {"backend-implement": "write"},
            frontend=True, says=says,
        )


def test_an_agent_cannot_excuse_a_story_in_which_nothing_changed(
    tmp_path, monkeypatch, project
):
    says = {"backend-implement": {"nothing_to_do": "looks done to me"}}
    with pytest.raises(GateFailedError, match="looks done to me.*no_change_expected"):
        _execute(tmp_path, monkeypatch, project, "classic", {}, says=says)


@pytest.mark.parametrize("methodology", sorted(GATES))
def test_a_story_can_say_that_no_change_is_expected(
    tmp_path, monkeypatch, project, methodology, caplog
):
    reason = "only edits files that Git ignores"
    result = _execute(
        tmp_path, monkeypatch, project, methodology, {},
        story={"no_change_expected": reason},
    )
    assert reason in str(result[GATES[methodology]].outputs["no_change_reasons"])
    assert reason in caplog.text


@pytest.mark.parametrize("value", [True, "", False])
def test_no_change_expected_needs_a_reason(tmp_path, monkeypatch, project, value):
    with pytest.raises(GateFailedError, match="changed no file"):
        _execute(
            tmp_path, monkeypatch, project, "classic", {},
            story={"no_change_expected": value},
        )


@pytest.mark.parametrize("action", ["ignored", "state", "other-worktree"])
def test_work_git_does_not_show_here_fails_and_says_how_to_allow_it(
    tmp_path, monkeypatch, project, action
):
    (project / ".gitignore").write_text("build/\n")
    _git(project, "add", "-A")
    _git(project, "commit", "-qm", "ignore")
    _git(project, "worktree", "add", "-q", str(tmp_path / "other"))
    actions = {"backend-implement": action}
    with pytest.raises(GateFailedError) as e:
        _execute(tmp_path, monkeypatch, project, "classic", actions)
    for limit in ("files Git ignores", ".pHive", "another worktree or branch", "submodule", "no_change_expected"):
        assert limit in str(e.value)
    story = {"no_change_expected": "the work is not in this folder"}
    _execute(tmp_path, monkeypatch, project, "classic", actions, story=story)


def test_the_documented_limits_are_the_real_ones(project, tmp_path):
    from hive.lib.dag_executor.executor.tree_state import tree_changed, tree_fingerprint

    def seen(action) -> bool:
        before = tree_fingerprint(project)
        action()
        return tree_changed(before, tree_fingerprint(project))

    library = tmp_path / "library"
    library.mkdir()
    for repo in (library, project / "nested"):
        repo.mkdir(exist_ok=True)
        _git(repo, "init", "-q")
        (repo / "a.txt").write_text("1\n")
        _git(repo, "add", "-A")
        _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "a")
    _git(project, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(library), "sub")
    _git(project, "commit", "-qm", "submodule")

    edit = lambda path, text: lambda: path.write_text(text)  # noqa: E731
    assert not seen(edit(project / "nested" / "a.txt", "2\n"))
    assert seen(edit(project / "sub" / "a.txt", "2\n"))
    assert not seen(edit(project / "sub" / "a.txt", "3\n"))  # already dirty
    # And what counts although it is no work:
    assert seen(edit(project / "junk.tmp", ""))
    assert seen(lambda: _git(project, "commit", "-q", "--allow-empty", "-m", "nothing"))


def test_second_run_in_the_same_folder_is_refused(tmp_path, monkeypatch, project):
    """Two agents in one folder would each be credited with the other's work."""
    from hive.lib.dag_executor.executor.tree_state import FolderBusyError, claim_folder

    package = project / "packages"
    package.mkdir()
    with claim_folder(package):  # same repository, other subfolder
        with pytest.raises(FolderBusyError, match="separate Git worktree"):
            _execute(tmp_path, monkeypatch, project, "classic", BOTH)
        assert pytest._hive_calls == []  # refused before any agent started
        _git(project, "worktree", "add", "-q", str(tmp_path / "other"))
        _execute(tmp_path, monkeypatch, tmp_path / "other", "classic", BOTH)
    _execute(tmp_path, monkeypatch, project, "classic", BOTH)


def test_a_dispatcher_used_without_the_front_door_is_refused_too(
    tmp_path, monkeypatch, project
):
    from types import SimpleNamespace

    from hive.lib.dag_executor.executor import AgentHandler, LocalAgentSpawn
    from hive.lib.dag_executor.executor.tree_state import FolderBusyError, claim_folder

    monkeypatch.setattr(LocalAgentSpawn, "_invoke_claude", lambda *a: "{}")
    handler = AgentHandler(LocalAgentSpawn(repo_root=project))
    node = SimpleNamespace(
        id="implement", agent="developer", step_file=None,
        outputs=[SimpleNamespace(name="tree_changed")],
    )
    with claim_folder(project):
        with pytest.raises(FolderBusyError):
            handler.handle(node, {}, "r1")
    assert handler.handle(node, {}, "r1").outputs["tree_changed"] is False


def test_parallel_implement_steps_of_one_run_take_turns(monkeypatch, project):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace

    from hive.lib.dag_executor.executor import AgentHandler, LocalAgentSpawn

    def fake(self, prompt, step_id):
        if step_id == "works":
            ready.wait(5)
            (project / "feature.py").write_text("x = 1\n")
        else:
            ready.set()
            time.sleep(0.3)
        return "{}"

    ready = threading.Event()
    monkeypatch.setattr(LocalAgentSpawn, "_invoke_claude", fake)
    handler = AgentHandler(LocalAgentSpawn(repo_root=project))
    outs = [SimpleNamespace(name="tree_changed")]
    nodes = [SimpleNamespace(id=i, agent="d", step_file=None, outputs=outs) for i in ("idle", "works")]
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(handler.handle, nodes[0], {}, "r1")
        ready.wait(5)
        second = pool.submit(handler.handle, nodes[1], {}, "r1")
    assert first.result().outputs["tree_changed"] is False
    assert second.result().outputs["tree_changed"] is True


def test_a_repeated_step_keeps_the_credit_for_its_first_try(monkeypatch, project):
    """The TDD gate re-runs `implement`; the second try may find the work done."""
    from types import SimpleNamespace

    from hive.lib.dag_executor.executor import AgentHandler, LocalAgentSpawn

    monkeypatch.setattr(
        LocalAgentSpawn, "_invoke_claude",
        lambda *a: (project / "feature.py").write_text("x = 1\n") and "{}",
    )
    handler = AgentHandler(LocalAgentSpawn(repo_root=project))
    outs = [SimpleNamespace(name="tree_changed")]
    node = SimpleNamespace(id="implement", agent="d", step_file=None, outputs=outs)
    assert handler.handle(node, {}, "r1").outputs["tree_changed"] is True
    assert handler.handle(node, {}, "r1").outputs["tree_changed"] is True
    assert handler.handle(node, {}, "r2").outputs["tree_changed"] is False


def test_graphs_declare_the_evidence_input():
    for methodology, gate in GATES.items():
        graph = load_workflow(WORKFLOWS / f"development.{methodology}.workflow.yaml")
        bound = [b for b in graph.nodes[gate].inputs if b.output_name == "tree_changed"]
        assert bound and all(b.optional for b in bound)


def test_multica_agents_are_not_asked_for_the_evidence():
    """Only the local runner sets it; a Multica brief must not demand it."""
    from hive.lib.dag_executor.executor.handlers.agent import _SPAWN_METADATA_OUTPUTS

    assert "tree_changed" in _SPAWN_METADATA_OUTPUTS
