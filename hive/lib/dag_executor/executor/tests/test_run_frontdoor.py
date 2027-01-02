"""s2 — tests for the production front door (binding assembly + selection + run)."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from hive.lib.dag_executor.executor import LocalAgentSpawn, MulticaAgentSpawn, StubAgentSpawn
from hive.lib.dag_executor.executor.errors import AgentHandlerError
from hive.lib.dag_executor.graph import NodeType
from hive.lib.dag_executor.run import (
    assemble_dispatcher,
    register_binding,
    resolve_spawn_binding,
    run,
)


def _write_workflow(tmp_path: Path) -> Path:
    wf = tmp_path / "frontdoor.workflow.yaml"
    wf.write_text(
        textwrap.dedent(
            """
            name: frontdoor-test
            description: minimal two-node agent graph for the front-door test
            version: "1.0.0"
            steps:
              - id: research
                agent: researcher
                task: do research
                depends_on: []
              - id: author
                agent: technical-writer
                task: write it up
                depends_on:
                  - research
            """
        ).strip()
        + "\n",
        encoding="utf-8",
    )
    return wf


# ---- binding selection -------------------------------------------------

def test_resolve_binding_defaults_to_local(tmp_path):
    name, spawn = resolve_spawn_binding(None, env={}, repo_root=tmp_path)
    assert name == "local"
    assert isinstance(spawn, LocalAgentSpawn)


def test_resolve_binding_env_override_local():
    name, spawn = resolve_spawn_binding(None, env={"HIVE_EXECUTION_MODE": "local"})
    assert name == "local"
    assert isinstance(spawn, LocalAgentSpawn)


def test_resolve_binding_explicit_beats_env():
    # explicit "local" wins even when env asks for multica
    name, _ = resolve_spawn_binding("local", env={"HIVE_EXECUTION_MODE": "multica"})
    assert name == "local"


def test_resolve_binding_multica_resolves(tmp_path):
    # s6: multica binding is now built — resolves to MulticaAgentSpawn
    name, spawn = resolve_spawn_binding("multica", env={}, repo_root=tmp_path)
    assert name == "multica"
    assert isinstance(spawn, MulticaAgentSpawn)


def test_resolve_binding_unknown_raises():
    with pytest.raises(ValueError, match="unknown spawn binding"):
        resolve_spawn_binding("nope", env={})


def test_register_binding_is_resolvable():
    sentinel = StubAgentSpawn()
    register_binding("fake-mode", lambda **_: sentinel)
    name, spawn = resolve_spawn_binding("fake-mode", env={})
    assert name == "fake-mode"
    assert spawn is sentinel


# ---- dispatcher assembly ----------------------------------------------

def test_assemble_dispatcher_registers_agent_handler():
    stub = StubAgentSpawn(canned_outputs={"n1": {"ok": True}})
    dispatcher = assemble_dispatcher(stub)

    class _Node:
        id = "n1"
        agent = "researcher"
        node_type = NodeType.AGENT
        step_file = None

    out = dispatcher.dispatch(_Node(), {}, "run-1")
    assert out.outputs == {"ok": True}
    assert stub.calls and stub.calls[0]["agent"] == "researcher"


# ---- end-to-end front door --------------------------------------------

def test_run_end_to_end_with_stub(tmp_path):
    wf = _write_workflow(tmp_path)
    stub = StubAgentSpawn(
        canned_outputs={"research": {"x": 1}, "author": {"y": 2}}
    )
    materialised = run(wf, spawn=stub, run_id="frontdoor-run")
    assert set(materialised) == {"research", "author"}
    assert materialised["research"].outputs == {"x": 1}
    assert materialised["author"].outputs == {"y": 2}
    # both agent nodes dispatched through the injected binding, in order
    assert [c["step_id"] for c in stub.calls] == ["research", "author"]


def test_run_persists_run_state(tmp_path):
    wf = _write_workflow(tmp_path)
    state = tmp_path / "run-state.json"
    stub = StubAgentSpawn(
        canned_outputs={"research": {"x": 1}, "author": {"y": 2}}
    )
    # run_id omitted -> run_workflow generates a schema-valid <ULID>-<slug> id
    run(wf, spawn=stub, run_state_path=state)
    assert state.exists(), "run_state file should be written when run_state_path is set"


# ---- L1: episode_hook fires on failure ----------------------------------------

class _FailingSpawn:
    """AgentSpawn that always raises AgentHandlerError on first node dispatch."""

    def __call__(
        self,
        agent: str,
        step_file_content: str,
        inputs: dict,
        run_id: str,
        step_id: str,
    ) -> dict:
        raise AgentHandlerError("intentional spawn failure")


def test_run_episode_hook_called_with_failed_status_on_exception(tmp_path):
    """L1: when run_workflow raises, episode_hook is called with status='failed'."""
    wf = _write_workflow(tmp_path)
    hook_calls: list[dict] = []

    def episode_hook(**kwargs):
        hook_calls.append(dict(kwargs))

    with pytest.raises(AgentHandlerError, match="intentional spawn failure"):
        run(wf, spawn=_FailingSpawn(), run_id="fail-run", episode_hook=episode_hook)

    assert len(hook_calls) == 1, "episode_hook must be called exactly once on failure"
    assert hook_calls[0]["status"] == "failed"
    assert hook_calls[0]["run_id"] == "fail-run"


def test_run_episode_hook_exception_does_not_suppress_original_error(tmp_path):
    """L1: if episode_hook itself raises on failure, the original exception still propagates."""
    wf = _write_workflow(tmp_path)

    def bad_hook(**kwargs):
        raise ValueError("hook error")

    with pytest.raises(AgentHandlerError, match="intentional spawn failure"):
        run(wf, spawn=_FailingSpawn(), run_id="fail-run2", episode_hook=bad_hook)


# ---------------------------------------------------------------------------
# #363 — one env name and one config file for the dispatcher and the runner
# ---------------------------------------------------------------------------


def _write_mode(path: Path, mode: str, flow: str = "execution") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{flow}:\n  mode: {mode}\n", encoding="utf-8")


@pytest.mark.parametrize("name", ["HIVE_EXECUTION_MODE", "HIVE_EXECUTE_MODE"])
def test_either_env_name_selects_the_binding(name, tmp_path):
    assert resolve_spawn_binding(env={name: "multica"}, repo_root=tmp_path)[0] == "multica"


def test_documented_env_name_wins_over_the_old_one(tmp_path):
    env = {"HIVE_EXECUTION_MODE": "local", "HIVE_EXECUTE_MODE": "multica"}
    assert resolve_spawn_binding(env=env, repo_root=tmp_path)[0] == "local"


def test_old_execute_name_does_not_affect_plan(tmp_path):
    env = {"HIVE_EXECUTE_MODE": "multica"}
    assert resolve_spawn_binding(env=env, repo_root=tmp_path, flow="planning")[0] == "local"


@pytest.mark.parametrize("rel", ["hive.config.yaml", ".pHive/hive.config.yaml"])
def test_either_config_file_selects_the_binding(rel, tmp_path):
    _write_mode(tmp_path / rel, "multica")
    assert resolve_spawn_binding(env={}, repo_root=tmp_path)[0] == "multica"


def test_root_config_wins_over_the_state_dir_config(tmp_path):
    _write_mode(tmp_path / "hive.config.yaml", "local")
    _write_mode(tmp_path / ".pHive" / "hive.config.yaml", "multica")
    assert resolve_spawn_binding(env={}, repo_root=tmp_path)[0] == "local"


@pytest.mark.parametrize("mode", ["auto", "sequential", "team"])
def test_in_session_modes_mean_local_for_the_runner(mode, tmp_path):
    _write_mode(tmp_path / "hive.config.yaml", mode)
    assert resolve_spawn_binding(env={}, repo_root=tmp_path)[0] == "local"
    assert resolve_spawn_binding(env={"HIVE_EXECUTION_MODE": mode}, repo_root=tmp_path)[0] == "local"


@pytest.mark.parametrize(
    "mode", ["sandcastle", "cc-workflows", "sessions", "team-cmux", "hive-dag", "multca"]
)
@pytest.mark.parametrize("where", ["root", "consumer", "env", "old env", "planning"])
def test_mode_this_runner_does_not_own_means_local_with_a_warning(
    tmp_path, caplog, mode, where
):
    """These were ignored before the setting was shared (#363); they must not crash."""
    env, flow = {}, "execution"
    if where == "root":
        _write_mode(tmp_path / "hive.config.yaml", mode)
    elif where == "consumer":
        _write_mode(tmp_path / ".pHive" / "hive.config.yaml", mode)
    elif where == "planning":
        flow = "planning"
        (tmp_path / "hive.config.yaml").write_text(f"planning:\n  mode: {mode}\n")
    else:
        env = {"HIVE_EXECUTION_MODE" if where == "env" else "HIVE_EXECUTE_MODE": mode}
    name, _ = resolve_spawn_binding(env=env, repo_root=tmp_path, flow=flow)
    assert name == "local"
    assert mode in caplog.text and "directly on this machine" in caplog.text


def test_binding_asked_for_by_name_must_exist(tmp_path):
    with pytest.raises(ValueError, match="sandcastle"):
        resolve_spawn_binding("sandcastle", env={}, repo_root=tmp_path)


def test_known_modes_do_not_warn(tmp_path, caplog):
    for mode in ("local", "auto", "team", "sequential"):
        resolve_spawn_binding(env={"HIVE_EXECUTION_MODE": mode}, repo_root=tmp_path)
    assert not caplog.text
