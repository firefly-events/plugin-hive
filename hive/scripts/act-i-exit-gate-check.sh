#!/usr/bin/env bash
# act-i-exit-gate-check.sh
#
# Closes the S7-kg-signal-production-emission outcome metric loop from the
# prior epic (kg-augmented-meta-signal). Run as a post-/meta-optimize-cycle
# verification hook out of step-08-close.md.
#
# Emits:
#   [kg-signal-revival] act-i-exit-gate: count=N
# And on the FIRST transition from zero → non-zero:
#   [kg-signal-revival] act-i-exit-gate: PASSED (closes S7 outcome metric)
#
# Idempotent — safe to re-run. A stamp file at $STAMP_PATH prevents the
# PASSED marker from firing more than once per install.
#
# Silent-no-op when kg.sqlite is missing (consistent with kg_emit fire-and-
# forget semantics).

set -u

# PANT-1651: user-level Hive state lives in HIVE_HOME (default ~/.claude/hive).
HIVE_HOME_DIR="${HIVE_HOME:-$HOME/.claude/hive}"
KG_DB="${HIVE_KG_SQLITE_PATH:-$HIVE_HOME_DIR/kg.sqlite}"
STAMP_PATH="${ACT_I_GATE_STAMP_PATH:-$HIVE_HOME_DIR/act-i-exit-gate-passed}"

if [ ! -f "$KG_DB" ]; then
  echo "[kg-signal-revival] act-i-exit-gate: count=0 (kg.sqlite absent at $KG_DB)"
  exit 0
fi

COUNT_SQL="SELECT COUNT(*) FROM triples WHERE predicate IN ('phase_failed','phase_blocked','superseded');"
# The sqlite3 CLI isn't installed everywhere (e.g. minimal hosts); fall back
# to Python's built-in sqlite3 module so the gate still counts correctly.
if command -v sqlite3 >/dev/null 2>&1; then
  count=$(sqlite3 "$KG_DB" "$COUNT_SQL" 2>/dev/null || echo 0)
elif command -v python3 >/dev/null 2>&1; then
  count=$(python3 -c 'import sqlite3, sys
con = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
print(con.execute(sys.argv[2]).fetchone()[0])' "$KG_DB" "$COUNT_SQL" 2>/dev/null || echo 0)
else
  count=0
fi

# Normalize to an integer; sqlite errors fall through as 0.
case "$count" in
  ''|*[!0-9]*) count=0 ;;
esac

echo "[kg-signal-revival] act-i-exit-gate: count=$count"

if [ "$count" -gt 0 ] && [ ! -f "$STAMP_PATH" ]; then
  echo "[kg-signal-revival] act-i-exit-gate: PASSED (closes S7 outcome metric)"
  mkdir -p "$(dirname "$STAMP_PATH")"
  date -u +"%Y-%m-%dT%H:%M:%SZ" > "$STAMP_PATH" || true
fi

exit 0
