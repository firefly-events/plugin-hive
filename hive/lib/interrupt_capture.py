#!/usr/bin/env python3
"""Record a story this session left running (#362).

Called by ``hooks/stop-interrupt-capture.sh``, which Claude Code runs at the end
of every turn. Almost every turn ends normally, so the default is to write
nothing. A record is written only when a story

* has ``status: in_progress`` in its YAML,
* was set to that status by this session, as its own transcript shows (another
  session may be running it right now), and
* has no episode marker saying it finished or failed (/execute leaves the status
  at ``in_progress`` until /review picks the story up),

and no background agent is still working. There is one record per session and
story. Any session's Stop removes a record once its story has ended.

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
_READ_ONLY = {"Read", "Grep", "Glob", "LS"}
# What a shell command searches for is not something it writes.
_SEARCH = re.compile(r"\b(?:[efz]?grep|rg|ag)\b[^\n;|&]*")
_SHELL_WRITE = re.compile(
    r"""\b(?:sed|perl|ruby|yq)\b[^\n;|&]*?\s(?:-\w*i|--in-?place)  # edits in place
      | >\s*["']?(?:\$|[^\s"';|&]*\.ya?ml)                         # writes a YAML file or "$file"
      | \btee\b
      | write_text|writeFile|\.write\(|dump\(                      # Python or Node
    """,
    re.VERBOSE,
)
_RECORD_NAME = re.compile(r"[0-9a-f]{12}-[0-9a-f]{8}\.yaml")


def _field(text: str, name: str) -> str | None:
    match = re.search(rf"^{name}:[ \t]*([^#\n]*)", text, re.MULTILINE)
    return match.group(1).strip().strip("\"'") if match else None


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _claims(transcript_path: str) -> list[tuple[str, str]]:
    """``(file path, whole input)`` of each tool call that wrote ``in_progress``."""
    found = []
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "in_progress" not in line:
                    continue
                try:
                    content = json.loads(line)["message"]["content"]
                except (KeyError, TypeError, ValueError):
                    continue
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    used = block.get("input")
                    if not isinstance(used, dict) or block.get("name") in _READ_ONLY:
                        continue
                    path = str(used.get("file_path") or "")
                    if path:
                        text = json.dumps(used)
                    else:  # only shell commands, and only those that write
                        text = _SEARCH.sub("", str(used.get("command") or ""))
                        if not _SHELL_WRITE.search(text):
                            continue
                    if "in_progress" in text:
                        found.append((path, text))
    except OSError:
        pass
    return found


def _claimed(epic: str, story: str, claims: list[tuple[str, str]]) -> bool:
    name = re.compile(rf"(?<![\w-]){re.escape(story)}(?![\w-])")
    for file_path, text in claims:
        if file_path:
            if file_path.replace("\\", "/").endswith(f"epics/{epic}/stories/{story}.yaml"):
                return True
        elif name.search(text):  # a shell command; the path may hold variables
            return True
    return False


def _has_ended(story_text: str, markers_dir: Path) -> bool:
    steps = re.findall(r"^\s*-?\s*id:[ \t]*(\S+)", story_text.partition("\nsteps:")[2], re.MULTILINE)
    last_steps = {"integrate", *(s.strip("\"'") for s in steps[-1:])}
    for marker in markers_dir.glob("*.yaml"):
        text = _read(marker)
        status = _field(text, "status")
        if status in _FAILED:
            return True
        # A whole story handed to Multica or CC Workflows leaves one "*-run" marker.
        if marker.stem.endswith("-run") and status in {"passed", "cancelled"}:
            return True
        if status == "completed" and (_field(text, "step_id") or marker.stem) in last_steps:
            return True
    return False


def _is_running(state_dir: Path, epic: str, story: str) -> bool:
    text = _read(state_dir / "epics" / epic / "stories" / f"{story}.yaml")
    return _field(text, "status") == "in_progress" and not _has_ended(
        text, state_dir / "episodes" / epic / story
    )


def _remove_finished(state_dir: Path) -> None:
    """Drop the records, of whichever session, whose story is no longer running."""
    for record in (state_dir / "interrupts").glob("*.yaml"):
        if not _RECORD_NAME.fullmatch(record.name):
            continue
        text = _read(record)
        epic, story = _field(text, "active_epic"), _field(text, "active_story")
        if epic and story and not _is_running(state_dir, epic, story):
            record.unlink(missing_ok=True)


def capture(state_dir: Path, payload: dict) -> None:
    _remove_finished(state_dir)
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return
    tasks = payload.get("background_tasks") or []
    if any(isinstance(t, dict) and t.get("status") == "running" for t in tasks):
        return

    running = [
        (path.parent.parent.name, path.stem)
        for path in sorted(state_dir.glob("epics/*/stories/*.yaml"))
        if _is_running(state_dir, path.parent.parent.name, path.stem)
    ]
    claims = _claims(str(payload.get("transcript_path") or "")) if running else []

    folder = state_dir / "interrupts"
    prefix = hashlib.sha256(session_id.encode()).hexdigest()[:12]
    wanted = {}
    for epic, story in running:
        if _claimed(epic, story, claims):
            key = hashlib.sha256(f"{epic}/{story}".encode()).hexdigest()[:8]
            wanted[folder / f"{prefix}-{key}.yaml"] = (epic, story)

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
