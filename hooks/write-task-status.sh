#!/usr/bin/env bash
# write-task-status.sh — how an agent says whether its task succeeded.
#
# The SubagentStop payload carries no exit status, so a dispatched agent runs
# this as its last action:
#
#   bash "${CLAUDE_PLUGIN_ROOT}/hooks/write-task-status.sh" success
#   bash "${CLAUDE_PLUGIN_ROOT}/hooks/write-task-status.sh" failure
#
# The command itself is the record: notify-agent-complete.sh finds it in the
# agent's own transcript. No file is written, because agents share a folder and
# one agent's file would be read as another's verdict (#361).
# Always exits 0, so it cannot fail the agent's own turn.

case "${1:-}" in
  success | failure) echo "Recorded: $1" ;;
  *) echo "usage: write-task-status.sh <success|failure>" >&2 ;;
esac
exit 0
