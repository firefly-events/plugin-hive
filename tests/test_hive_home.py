"""PANT-1651 item 2: user-level Hive state resolves from HIVE_HOME.

``~/.claude/hive`` is only the default. Every Python reader of ``kg.sqlite``
and the memories root follows ``HIVE_HOME`` (and the per-file
``HIVE_KG_SQLITE_PATH`` override still wins). The JS mirror
(``hive/lib/hive-home.js``) must agree.

Run from the repo root with:

    python3 -m pytest tests/test_hive_home.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from hive.lib import hive_home as hh

REPO_ROOT = Path(__file__).resolve().parents[1]

KG_DEFAULT_CONSTANTS = [
    ("hive.lib.kg_stats", "DEFAULT_DB_PATH"),
    ("hive.lib.kg_why", "DEFAULT_DB_PATH"),
    ("hive.lib.kg_emit", "DEFAULT_KG_SQLITE_PATH"),
    ("hive.lib.kg_bootstrap", "DEFAULT_KG_SQLITE_PATH"),
    ("hive.lib.kg_signal.miss_reason", "DEFAULT_KG_SQLITE_PATH"),
]


def test_default_is_claude_hive_under_home(tmp_path):
    env = {"HOME": str(tmp_path)}
    # Path.home() reads HOME; pass env explicitly for the HIVE_HOME lookup.
    assert hh.hive_home(env).name == "hive"
    assert hh.hive_home(env).parent.name == ".claude"


def test_hive_home_env_wins_and_expands_tilde(tmp_path):
    assert hh.hive_home({"HIVE_HOME": str(tmp_path)}) == tmp_path
    assert hh.hive_home({"HIVE_HOME": "~/elsewhere"}) == Path.home() / "elsewhere"
    assert hh.hive_home({"HIVE_HOME": "   "}).parts[-2:] == (".claude", "hive")


def test_kg_sqlite_path_precedence(tmp_path):
    assert hh.kg_sqlite_path({"HIVE_HOME": str(tmp_path)}) == tmp_path / "kg.sqlite"
    explicit = tmp_path / "other.sqlite"
    assert hh.kg_sqlite_path(
        {"HIVE_HOME": str(tmp_path), "HIVE_KG_SQLITE_PATH": str(explicit)}
    ) == explicit


def _defaults_in_subprocess(env_overrides: dict[str, str]) -> dict[str, str]:
    code = (
        "import importlib, json, sys\n"
        "out = {}\n"
        f"for mod, attr in {KG_DEFAULT_CONSTANTS!r}:\n"
        "    out[mod] = str(getattr(importlib.import_module(mod), attr))\n"
        "from hive.lib.artifact_lifecycle import exclusions\n"
        "out['exclusions'] = [str(p) for p in exclusions._hard_exclude_roots()]\n"
        "print(json.dumps(out))\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("HIVE_HOME", "HIVE_KG_SQLITE_PATH")}
    env.update(env_overrides)
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO_ROOT, env=env,
        capture_output=True, text=True, check=True,
    )
    return json.loads(proc.stdout)


def test_kg_readers_and_exclusions_follow_hive_home(tmp_path):
    hive_dir = (tmp_path / "pantheon").resolve()
    out = _defaults_in_subprocess({"HIVE_HOME": str(hive_dir)})
    for mod, _ in KG_DEFAULT_CONSTANTS:
        assert out[mod] == str(hive_dir / "kg.sqlite"), mod
    assert str(hive_dir / "memories") in out["exclusions"]
    assert str(hive_dir / "kg.sqlite") in out["exclusions"]


def test_kg_readers_default_without_hive_home(tmp_path):
    home = tmp_path.resolve()
    out = _defaults_in_subprocess({"HOME": str(home)})
    for mod, _ in KG_DEFAULT_CONSTANTS:
        assert out[mod] == str(home / ".claude" / "hive" / "kg.sqlite"), mod


def test_js_mirror_agrees(tmp_path):
    script = (
        "import { hiveHome, kgSqlitePath } from './hive/lib/hive-home.js';"
        "console.log(JSON.stringify({ home: hiveHome(), kg: kgSqlitePath() }));"
    )
    env = {k: v for k, v in os.environ.items() if k != "HIVE_KG_SQLITE_PATH"}
    env["HIVE_HOME"] = str(tmp_path)
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO_ROOT, env=env,
        capture_output=True, text=True, check=True,
    )
    out = json.loads(proc.stdout)
    assert out == {"home": str(tmp_path), "kg": str(tmp_path / "kg.sqlite")}
