#!/usr/bin/env bash
# chromadb-session-start.sh — SessionStart entrypoint for the optional
# ChromaDB sidecar (PANT-1651).
#
# Does nothing (no login shell, no files, no process) unless:
#   - the session's project is a Hive project (hooks/common.sh guard), and
#   - HIVE_CHROMADB is not "off"/"0"/"false", and
#   - a `chroma` binary is on PATH (plain or login-shell PATH).
# Otherwise it starts hive/scripts/chromadb-start.sh detached, so session
# startup never waits on it. Always exits 0.

set -uo pipefail

PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HIVE_ROOT="${HIVE_ROOT:-${CLAUDE_PROJECT_DIR:-$PLUGIN_ROOT}}"
. "$PLUGIN_ROOT/hooks/common.sh" || exit 0
set +e

_hive_hook_guard

case "${HIVE_CHROMADB:-}" in
  off|OFF|0|false|FALSE|no|NO) exit 0 ;;
esac

# pipx/pip --user installs often sit on a PATH only the login profile sets,
# so fall back to a login shell for the lookup, and only for the lookup.
if ! command -v chroma >/dev/null 2>&1; then
  bash -lc 'command -v chroma' >/dev/null 2>&1 </dev/null || exit 0
fi

nohup bash -lc 'exec bash "$0"' "$PLUGIN_ROOT/hive/scripts/chromadb-start.sh" \
  >/dev/null 2>&1 </dev/null &
disown 2>/dev/null || true
exit 0
