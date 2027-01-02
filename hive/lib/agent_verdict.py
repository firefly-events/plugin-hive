#!/usr/bin/env python3
"""Print how an agent said it finished, from that agent's own transcript (#361).

Agents run ``write-task-status.sh success|failure`` as their last action. Several
agents can share a folder, so the transcript is the only record that is certain
to belong to one agent. Prints nothing when the agent never reported.

Usage: agent_verdict.py <agent-transcript.jsonl>
"""

from __future__ import annotations

import json
import re
import sys

_REPORT = re.compile(r"write-task-status\.sh[\"']?\s+[\"']?(success|failure)\b")


def reported_verdict(transcript_path: str) -> str | None:
    verdict = None
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "write-task-status" not in line:
                    continue
                try:
                    content = json.loads(line)["message"]["content"]
                except (KeyError, TypeError, ValueError):
                    continue
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    command = (block.get("input") or {}).get("command")
                    found = _REPORT.findall(command) if isinstance(command, str) else []
                    if found:
                        verdict = found[-1]
    except OSError:
        return None
    return verdict


if __name__ == "__main__":
    print(reported_verdict(sys.argv[1] if len(sys.argv) > 1 else "") or "")
