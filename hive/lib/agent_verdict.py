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
* nothing asked the agent for more afterwards. A new message, which is also how
  a fork's own task begins, starts a new piece of work.

The last attempt decides: one that does not count also cancels an older report.

Usage: agent_verdict.py <agent-transcript.jsonl>
"""

from __future__ import annotations

import json
import re
import sys

_SCRIPT = "write-task-status.sh"
# The path may not hold anything that runs another command: no quotes, `...`,
# $(...), ; | & or newline. Without quotes it cannot hold a space either.
_ROOT = r"(?:\$\{CLAUDE_PLUGIN_ROOT\}|\$CLAUDE_PLUGIN_ROOT)?"
_SAFE = r"[^\"'`$;|&<>()\n]*"
_BARE = r"[^\"'`$;|&<>()\s]*"
_END = r"hooks/write-task-status\.sh"
_REPORT = re.compile(
    r"\s*(?:bash\s+)?"
    rf"(?:\"{_ROOT}{_SAFE}{_END}\"|'{_SAFE}{_END}'|{_ROOT}{_BARE}{_END})"
    r"[ \t]+(?P<q>[\"']?)(?P<verdict>success|failure)(?P=q)\s*"
)


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    return "\n".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))


def reported_verdict(transcript_path: str) -> str | None:
    verdict = None
    waiting: dict[str, str] = {}  # tool call id -> verdict, until its result arrives
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    entry = json.loads(line)
                    kind = entry.get("type")
                    message = entry.get("message")
                    content = message.get("content") if isinstance(message, dict) else None
                except (AttributeError, ValueError):
                    continue
                blocks = content if isinstance(content, list) else []
                blocks = [b for b in blocks if isinstance(b, dict)]

                if kind == "assistant":
                    for block in blocks:
                        used = block.get("input")
                        command = used.get("command") if isinstance(used, dict) else None
                        if (
                            block.get("type") != "tool_use"
                            or not isinstance(command, str)
                            or _SCRIPT not in command
                        ):
                            continue
                        verdict = None
                        waiting.clear()
                        report = _REPORT.fullmatch(command)
                        if report:
                            waiting[str(block.get("id"))] = report["verdict"]
                elif kind == "user":
                    for block in blocks:
                        if block.get("type") != "tool_result":
                            continue
                        said = waiting.pop(str(block.get("tool_use_id")), None)
                        if (
                            said
                            and not block.get("is_error")
                            and f"Recorded: {said}" in _text(block.get("content")).splitlines()
                        ):
                            verdict = said
                    if isinstance(content, str) or any(
                        b.get("type") != "tool_result" for b in blocks
                    ):
                        verdict = None
                        waiting.clear()
                elif kind == "fork-context-ref":
                    verdict = None
                    waiting.clear()
    except OSError:
        return None
    return verdict


if __name__ == "__main__":
    print(reported_verdict(sys.argv[1] if len(sys.argv) > 1 else "") or "")
