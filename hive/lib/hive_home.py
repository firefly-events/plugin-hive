"""User-level Hive state directory (PANT-1651).

Cross-project Hive state (agent memories, the memory wiki, ``kg.sqlite``,
the ChromaDB sidecar's pid/port/log, the projects registry) lives in one
directory. It used to be hard-coded to ``~/.claude/hive``; it now resolves
from ``HIVE_HOME`` so an installation can keep it elsewhere (e.g. a shared
volume) and never write into the user's home directory.

Resolution: ``$HIVE_HOME`` (``~`` expanded) > ``~/.claude/hive``.

Per-file overrides that already existed (``HIVE_KG_SQLITE_PATH``,
``HIVE_PROJECTS_REGISTRY``) still win over this directory.

Keep in step with ``hive/lib/hive-home.js`` and ``_resolve_hive_home`` in
``hooks/common.sh``.
"""

from __future__ import annotations

import os
from pathlib import Path

HIVE_HOME_ENV = "HIVE_HOME"


def hive_home(env: os._Environ[str] | dict[str, str] | None = None) -> Path:
    """Return the user-level Hive state directory (not created)."""
    source = os.environ if env is None else env
    value = (source.get(HIVE_HOME_ENV) or "").strip()
    if value:
        return Path(value).expanduser()
    return Path.home() / ".claude" / "hive"


def kg_sqlite_path(env: os._Environ[str] | dict[str, str] | None = None) -> Path:
    """``$HIVE_KG_SQLITE_PATH`` if set, else ``<hive_home>/kg.sqlite``."""
    source = os.environ if env is None else env
    value = (source.get("HIVE_KG_SQLITE_PATH") or "").strip()
    if value:
        return Path(value).expanduser()
    return hive_home(source) / "kg.sqlite"
