/**
 * User-level Hive state directory (PANT-1651).
 *
 * Cross-project Hive state (agent memories, memory wiki, kg.sqlite, ChromaDB
 * pid/port/log, projects registry) resolves from HIVE_HOME instead of a
 * hard-coded ~/.claude/hive.
 *
 * Resolution: $HIVE_HOME (~ expanded) > ~/.claude/hive.
 * Per-file overrides (HIVE_KG_SQLITE_PATH, HIVE_PROJECTS_REGISTRY) still win.
 *
 * Keep in step with hive/lib/hive_home.py and _resolve_hive_home in
 * hooks/common.sh. ESM (hive/lib is "type": "module"); CJS callers can
 * require() it on Node >= 20.19.
 */

import os from 'node:os';
import path from 'node:path';

function expandHome(value) {
  if (value === '~') return os.homedir();
  if (value.startsWith('~/')) return path.join(os.homedir(), value.slice(2));
  return value;
}

export function hiveHome(env = process.env) {
  const value = (env.HIVE_HOME || '').trim();
  if (value) return path.resolve(expandHome(value));
  return path.join(os.homedir(), '.claude', 'hive');
}

export function kgSqlitePath(env = process.env) {
  const value = (env.HIVE_KG_SQLITE_PATH || '').trim();
  if (value) return path.resolve(expandHome(value));
  return path.join(hiveHome(env), 'kg.sqlite');
}
