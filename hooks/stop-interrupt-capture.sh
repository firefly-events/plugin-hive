#!/usr/bin/env bash
# stop-interrupt-capture.sh — record a story that was still running when the
# session stopped.
#
# The Stop hook runs at the end of every turn, in every project. This entrypoint
# finds the project and its state dir; hive/lib/interrupt_capture.py decides
# whether anything was interrupted. Usually nothing was, and no file is written.
# Always exits 0: a broken record must not break the session.

set -uo pipefail

PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HIVE_ROOT="${HIVE_ROOT:-${CLAUDE_PROJECT_DIR:-$PLUGIN_ROOT}}"
. "$PLUGIN_ROOT/hooks/common.sh"
set +e

# PANT-1651: no-op outside Hive projects (no .pHive/ in $HOME or unrelated
# repos). Resolve relative state paths from the project dir, not whatever
# directory the hook process happens to start in.
_hive_hook_guard
cd "$(_hive_project_dir)" 2>/dev/null || exit 0
command -v python3 &>/dev/null || exit 0

state_dir=$(_resolve_state_dir)
[ -d "$state_dir/epics" ] || exit 0

PYTHONDONTWRITEBYTECODE=1 python3 "$PLUGIN_ROOT/hive/lib/interrupt_capture.py" "$state_dir" 2>/dev/null
exit 0
