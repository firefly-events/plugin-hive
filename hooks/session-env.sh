#!/usr/bin/env bash
# session-env.sh — SessionStart: tell this session's shells where Hive is installed.
#
# Agents report with `bash "${HIVE_PLUGIN_ROOT}/hooks/write-task-status.sh" ...`
# (hive/references/completion-contract.md). Claude Code sets CLAUDE_PLUGIN_ROOT
# for hooks only, not in an agent's shell, so that command could never run there
# (#361). Lines added to $CLAUDE_ENV_FILE do reach those shells. The name is
# Hive's own: a shared one would point other plugins at Hive's folder.
#
# Without a usable $CLAUDE_ENV_FILE it prints what to do instead; Claude Code adds
# that text to the session. Always exits 0.

set -uo pipefail

PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HIVE_ROOT="${HIVE_ROOT:-${CLAUDE_PROJECT_DIR:-$PLUGIN_ROOT}}"
. "$PLUGIN_ROOT/hooks/common.sh"
set +e

_hive_hook_guard

# Single quotes keep every character; an apostrophe is closed, escaped, reopened.
# sed, not ${PLUGIN_ROOT//...}: bash versions disagree on how quotes in that
# expansion's replacement are kept (macOS's bash 3.2 kept them in the path).
root="$(printf '%s\n' "$PLUGIN_ROOT" | sed "s/'/'\\\\''/g")"
line="export HIVE_PLUGIN_ROOT='$root'"

file="${CLAUDE_ENV_FILE:-}"
if [ -n "$file" ]; then
  # A resumed session may bring its file along. The last line decides, so only
  # skip when that is already ours.
  last="$(grep '^export HIVE_PLUGIN_ROOT=' "$file" 2>/dev/null | tail -n 1)"
  [ "$last" = "$line" ] && exit 0
  # The leading newline is for a last line that has none.
  { printf '\n%s\n' "$line" >> "$file"; } 2>/dev/null && exit 0
fi

cat <<EOF
Hive could not set HIVE_PLUGIN_ROOT for this session's shells (CLAUDE_ENV_FILE is missing or not writable).
When you put the Completion Contract in an agent's prompt, replace \${HIVE_PLUGIN_ROOT} with this path:
$PLUGIN_ROOT
Otherwise the agent cannot report, and its work is recorded as unknown.
EOF
exit 0
