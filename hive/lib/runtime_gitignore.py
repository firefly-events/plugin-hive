#!/usr/bin/env python3
"""Add the files Hive writes on its own to the project's .gitignore.

/plan refuses to start with uncommitted files, so files that hooks and runs
create by themselves must not show up in ``git status``. Plans, stories, episode
markers and the project profile are not listed: those are worth committing.

Usage, from the project root: runtime_gitignore.py
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hive.lib.config import resolve_state_dir  # noqa: E402

STATE_ENTRIES = (
    "interrupts/",
    "session-effort.txt",
    "agent-complete/",
    "metrics/events/",
    "metrics/.skill-markers/",
    "dag-outputs/",
    "runs/",
)
ROOT_ENTRIES = (".hive-task-status.json",)
HEADER = "# Files Hive writes on its own (added by /plugin-hive:kickoff)"


def entries(project: Path) -> list[str]:
    """Patterns start with ``/``: only these places, never ``src/runs/``."""
    found = [f"/{entry}" for entry in ROOT_ENTRIES]
    state_dir = Path(resolve_state_dir(cwd=project, env=dict(os.environ)))
    try:
        relative = state_dir.relative_to(project.resolve()).as_posix()
    except ValueError:
        return found  # outside the project: nothing for its .gitignore to do
    literal = re.sub(r"([\\*?\[\]])", r"\\\1", relative)
    prefix = "/" if relative == "." else f"/{literal}/"
    return [f"{prefix}{entry}" for entry in STATE_ENTRIES] + found


def update(project: Path) -> list[str]:
    """Append the missing entries and return them.

    Works on bytes: the file may use Windows line endings or another encoding,
    and what is already there must stay exactly as it is.
    """
    path = project / ".gitignore"
    data = path.read_bytes() if path.exists() else b""
    present = {line.strip().lstrip(b"/") for line in data.splitlines()}
    missing = [e for e in entries(project) if os.fsencode(e.lstrip("/")) not in present]
    if missing:
        newline = b"\r\n" if data.count(b"\r\n") * 2 > data.count(b"\n") else b"\n"
        gap = b"" if not data else (newline if data.endswith(b"\n") else newline * 2)
        lines = [os.fsencode(line) for line in (HEADER, *missing)]
        path.write_bytes(data + gap + newline.join(lines) + newline)
    return missing


def main() -> int:
    missing = update(Path.cwd())
    if missing:
        print("Updated .gitignore: " + ", ".join(missing))
    else:
        print("Hive's runtime files are already in .gitignore.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
