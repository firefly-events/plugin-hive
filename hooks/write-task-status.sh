#!/usr/bin/env bash
# write-task-status.sh — how an agent says whether its task succeeded.
#
# The SubagentStop payload carries no exit status, so a dispatched agent runs
# this as its last action:
#
#   bash "${HIVE_PLUGIN_ROOT}/hooks/write-task-status.sh" success
#   bash "${HIVE_PLUGIN_ROOT}/hooks/write-task-status.sh" failure
#
# (session-env.sh sets HIVE_PLUGIN_ROOT when a session starts.)
#
# Run it as a command of its own, after reading the results of the checks. The
# command and its output are the record: notify-agent-complete.sh finds them in
# the agent's own transcript, and ignores a report chained to anything else. No
# file is written, because agents share a folder and one agent's file would be
# read as another's verdict (#361).
# Always exits 0, so it cannot fail the agent's own turn.

case "${1:-}" in
  success | failure) echo "Recorded: $1" ;;
  *) echo "usage: write-task-status.sh <success|failure>" >&2 ;;
esac
exit 0
