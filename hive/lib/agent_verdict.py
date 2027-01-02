#!/usr/bin/env python3
"""Print how an agent said it finished, from that agent's own transcript (#361).

Agents run ``write-task-status.sh success|failure`` as their last action. Several
agents can share a folder, so the transcript is the only record that is certain
to belong to one agent. Prints nothing when the agent never reported.

A report counts only when

* it is the whole command. In ``npm test && write-task-status.sh success`` the
  text is there whether or not the tests passed;
* its result shows that it ran: no error, no denial, and the script's own
  ``Recorded: <verdict>``; and
* it is the agent's last tool call, and was not sent together with others, whose
  results the agent could not have read yet.

So a message after the report changes nothing by itself, but once the agent works
on it, it has to report again. A fork starts without its parent's report.

Usage: agent_verdict.py <agent-transcript.jsonl>
"""

from __future__ import annotations

import json
import re
import sys

# The path may not hold anything that runs another command. Between double quotes
# that is ` and $ (except our own variable). Without quotes it is anything special
# to the shell, unless escaped with a backslash.
_ROOT = r"(?:\$\{(?:HIVE|CLAUDE)_PLUGIN_ROOT\}|\$(?:HIVE|CLAUDE)_PLUGIN_ROOT)?"
_DOUBLE = r"[^\"`$\n]*"
_SINGLE = r"(?:[^'\n]|'\\'')*"
_BARE = r"(?:[^\"'`$;|&<>()\s\\]|\\[^\n])*"
_END = r"hooks[\\/]write-task-status\.sh"
_REPORT = re.compile(
    r"\s*(?:bash\s+)?"
    rf"(?:\"{_ROOT}{_DOUBLE}{_END}\"|'{_SINGLE}{_END}'|{_ROOT}{_BARE}{_END})"
    r"[ \t]+(?P<q>[\"']?)(?P<verdict>success|failure)(?P=q)\s*"
)


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    return "\n".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))


def reported_verdict(transcript_path: str) -> str | None:
    verdict = None
    report: tuple[object, str] | None = None  # (tool call id, verdict) without its result
    unanswered: set[object] = set()  # every tool call without its result
    last_turn: object = None  # message id of the latest tool call
    forked = False  # until the fork's own task, entries belong to its parent
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                    kind = entry.get("type")
                    message = entry.get("message")
                    message = message if isinstance(message, dict) else {}
                except (AttributeError, ValueError):
                    continue
                content = message.get("content")
                blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []

                if kind == "assistant":
                    for block in blocks:
                        if block.get("type") != "tool_use":
                            continue
                        # Calls of one turn share a message id; each is its own entry.
                        turn = message.get("id")
                        alone = not unanswered and (turn is None or turn != last_turn)
                        last_turn = turn
                        unanswered.add(block.get("id"))
                        verdict = report = None
                        used = block.get("input")
                        command = used.get("command") if isinstance(used, dict) else None
                        found = _REPORT.fullmatch(command) if isinstance(command, str) else None
                        if found and alone:
                            report = (block.get("id"), found["verdict"])
                elif kind == "user":
                    results = [b for b in blocks if b.get("type") == "tool_result"]
                    for block in results:
                        unanswered.discard(block.get("tool_use_id"))
                        if report and report[0] == block.get("tool_use_id"):
                            said = f"Recorded: {report[1]}"
                            if (
                                not block.get("is_error")
                                and said in _text(block.get("content")).splitlines()
                            ):
                                verdict = report[1]
                            report = None
                    if isinstance(content, str) or len(results) < len(blocks):
                        # Calls still open were interrupted by this message.
                        report = None
                        unanswered.clear()
                        # A fork's own task arrives with its parent's last result.
                        if results:
                            verdict = None
                        if forked:
                            verdict, forked = None, False
                elif kind == "fork-context-ref":
                    verdict, report, forked = None, None, True
    except OSError:
        return None
    return verdict


if __name__ == "__main__":
    print(reported_verdict(sys.argv[1] if len(sys.argv) > 1 else "") or "")
