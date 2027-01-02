#!/usr/bin/env python3
"""Record a story this session left running (#362).

Called by ``hooks/stop-interrupt-capture.sh``, which Claude Code runs at the end
of every turn. Almost every turn ends normally, so the default is to write
nothing. A record is written only when a story

* has ``status: in_progress`` in its YAML,
* was last written during this session, and
* has no episode marker saying it finished or failed (/execute leaves the status
  at ``in_progress`` until /review picks the story up),

and no background agent is still working. There is one record per session and
story; it is removed again when the same session gets the story finished.

Usage: interrupt_capture.py <state-dir>   (Stop hook payload on stdin)
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_FAILED = {"failed", "escalated"}


def _field(text: str, name: str) -> str | None:
    match = re.search(rf"^{name}:[ \t]*([^#\n]*)", text, re.MULTILINE)
    return match.group(1).strip().strip("\"'") if match else None


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def session_started_at(transcript_path: str) -> float | None:
    """Epoch seconds of the first timestamped transcript entry."""
    try:
        with open(transcript_path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    stamp = json.loads(line).get("timestamp")
                    if stamp:
                        return datetime.fromisoformat(
                            stamp.replace("Z", "+00:00")
                        ).timestamp()
                except (AttributeError, TypeError, ValueError):
                    continue
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _has_ended(story_text: str, markers_dir: Path) -> bool:
    steps = re.findall(r"^\s*-?\s*id:[ \t]*(\S+)", story_text.partition("\nsteps:")[2], re.MULTILINE)
    last_steps = {"integrate", *(s.strip("\"'") for s in steps[-1:])}
    for marker in markers_dir.glob("*.yaml"):
        text = _read(marker)
        status = _field(text, "status")
        if status in _FAILED:
            return True
        if status == "completed" and (_field(text, "step_id") or marker.stem) in last_steps:
            return True
    return False


def running_stories(state_dir: Path, since: float) -> list[tuple[str, str]]:
    found = []
    for path in sorted(state_dir.glob("epics/*/stories/*.yaml")):
        try:
            if path.stat().st_mtime < since:
                continue
        except OSError:
            continue
        text = _read(path)
        epic, story = path.parent.parent.name, path.stem
        if _field(text, "status") == "in_progress" and not _has_ended(
            text, state_dir / "episodes" / epic / story
        ):
            found.append((epic, story))
    return found


def capture(state_dir: Path, payload: dict) -> None:
    session_id = payload.get("session_id")
    started = session_started_at(payload.get("transcript_path") or "")
    if not isinstance(session_id, str) or not session_id or started is None:
        return
    tasks = payload.get("background_tasks") or []
    if any(isinstance(t, dict) and t.get("status") == "running" for t in tasks):
        return

    folder = state_dir / "interrupts"
    prefix = hashlib.sha256(session_id.encode()).hexdigest()[:12]
    wanted = {}
    for epic, story in running_stories(state_dir, started):
        key = hashlib.sha256(f"{epic}/{story}".encode()).hexdigest()[:8]
        wanted[folder / f"{prefix}-{key}.yaml"] = (epic, story)

    for old in folder.glob(f"{prefix}-*.yaml"):
        if old not in wanted:
            old.unlink()
    for path, (epic, story) in wanted.items():
        if path.exists():
            continue
        folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        path.write_text(
            f"interrupted_at: {json.dumps(now)}\n"
            "interruption_type: forced_stop\n"
            f"session_id: {json.dumps(session_id)}\n"
            f"active_epic: {json.dumps(epic)}\n"
            f"active_story: {json.dumps(story)}\n"
            "active_step: null\n",
            encoding="utf-8",
        )


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if isinstance(payload, dict):
        capture(Path(sys.argv[1]), payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
