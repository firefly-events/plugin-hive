"""hive/lib/kickoff_progress.py

Run-scoped record of the headless kickoff phases a run has already finished
(PANT-2120). Behaviour is described in hive/references/kickoff-protocol.md
under "Headless Mode" -> "Run-scoped progress".

Why it exists: a headless driver (Minerva's forked driver) re-dispatches the
ORIGINAL `/hive:kickoff` prompt after every answered envelope, so kickoff
restarts from Step 1 each time. The gateway deletes each envelope as it
consumes it (question-envelope-schema.md, "Deletion on consume"), and the
per-step idempotent guards cannot tell "this run already answered it" from
"an earlier kickoff left it on disk". Without this record every restart
re-asks the phases it already passed and kickoff never gets past them.

The driver exports a stable `HIVE_RUN_ID` for every invocation of one run.
The record is keyed by it: a phase counts as done only for the same run id,
so a real re-kickoff (a new run id) still gets the preservation prompts.
With no `HIVE_RUN_ID` set, nothing is recorded and nothing is skipped, which
is exactly the pre-PANT-2120 behaviour.

Shape of `.pHive/kickoff/progress.yaml`:

    run_id: <HIVE_RUN_ID>
    completed_phases: [1a, project-classification, ...]
    results: {scenario-detect: brownfield}   # optional per-phase values

CLI (for a skill driving this from a shell):

    python3 -m hive.lib.kickoff_progress check <phase>   # exit 0 = done, 1 = not done
    python3 -m hive.lib.kickoff_progress mark <phase> [<result>]
    python3 -m hive.lib.kickoff_progress result <phase>  # prints the stored result
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from hive.lib.question_gateway import _read_yaml, _write_yaml

RUN_ID_ENV = "HIVE_RUN_ID"
DEFAULT_PROGRESS_PATH = Path.cwd() / ".pHive" / "kickoff" / "progress.yaml"


def current_run_id(env: dict[str, str] | None = None) -> str | None:
    value = (env if env is not None else os.environ).get(RUN_ID_ENV, "")
    value = value.strip()
    return value or None


def _path(progress_path: str | Path | None) -> Path:
    return Path(progress_path) if progress_path is not None else DEFAULT_PROGRESS_PATH


def read_progress(run_id: str | None = None, progress_path: str | Path | None = None) -> dict[str, Any] | None:
    """The record for `run_id` (default: $HIVE_RUN_ID), or None when there is
    no run id, no file, or the file belongs to a different run."""
    run_id = run_id if run_id is not None else current_run_id()
    if not run_id:
        return None
    data = _read_yaml(_path(progress_path))
    if not data or data.get("run_id") != run_id:
        return None
    phases = data.get("completed_phases")
    results = data.get("results")
    return {
        "run_id": run_id,
        "completed_phases": [str(p) for p in phases] if isinstance(phases, list) else [],
        "results": dict(results) if isinstance(results, dict) else {},
    }


def is_phase_done(phase: str, run_id: str | None = None, progress_path: str | Path | None = None) -> bool:
    progress = read_progress(run_id, progress_path)
    return progress is not None and phase in progress["completed_phases"]


def phase_result(phase: str, run_id: str | None = None, progress_path: str | Path | None = None) -> Any:
    progress = read_progress(run_id, progress_path)
    return progress["results"].get(phase) if progress else None


def mark_phase_done(
    phase: str,
    result: Any = None,
    run_id: str | None = None,
    progress_path: str | Path | None = None,
) -> bool:
    """Record `phase` as finished for this run. Call it only AFTER the phase's
    answers are persisted to their real destination. A record left by a
    different run is replaced, not merged. Returns False (and writes nothing)
    when there is no run id."""
    run_id = run_id if run_id is not None else current_run_id()
    if not run_id:
        return False
    path = _path(progress_path)
    progress = read_progress(run_id, path) or {"run_id": run_id, "completed_phases": [], "results": {}}
    if phase not in progress["completed_phases"]:
        progress["completed_phases"].append(phase)
    if result is not None:
        progress["results"][phase] = result
    record: dict[str, Any] = {"run_id": run_id, "completed_phases": progress["completed_phases"]}
    if progress["results"]:
        record["results"] = progress["results"]
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    _write_yaml(tmp, record)
    os.replace(tmp, path)
    return True


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in {"check", "mark", "result"}:
        print("usage: kickoff_progress (check|result) <phase> | mark <phase> [<result>]", file=sys.stderr)
        return 2
    command, phase = argv[0], argv[1]
    if command == "check":
        return 0 if is_phase_done(phase) else 1
    if command == "result":
        value = phase_result(phase)
        if value is None:
            return 1
        print(value)
        return 0
    if not mark_phase_done(phase, argv[2] if len(argv) > 2 else None):
        print(f"kickoff_progress: {RUN_ID_ENV} is not set; nothing recorded", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
