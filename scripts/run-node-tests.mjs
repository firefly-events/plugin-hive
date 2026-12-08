#!/usr/bin/env node
// Root Node test runner (`npm test`).
//
// Runs the files a bare `node --test` would pick up (Node's default patterns),
// minus the ones written for vitest. Those import from 'vitest' and fail under
// node:test; hive/lib's own `npm test` runs them with vitest instead, and its
// `vitest run` file list is the source of truth for which files to skip here.
//
// Usage: node scripts/run-node-tests.mjs [--list] [extra node --test flags]
// Concurrency defaults to 4 (override with --test-concurrency=N or
// HIVE_TEST_CONCURRENCY), because os.cpus() reports the host, not this
// process's CPU share.

import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const SKIP_DIRS = new Set(['node_modules', '.git']);
// Node's default --test patterns: **/*.test.*, **/*-test.*, **/*_test.*,
// **/test-*.*, **/test.*, and every script under a test/ directory. When the
// running Node strips types (22.18+ by default), .ts/.mts/.cts count too.
const EXT = process.features?.typescript ? '(c|m)?[jt]s' : '(c|m)?js';
const JS_EXT = new RegExp(`\\.${EXT}$`);
const NAME_PATTERNS = [`\\.test\\.${EXT}$`, `-test\\.${EXT}$`, `_test\\.${EXT}$`, `^test-.*\\.${EXT}$`, `^test\\.${EXT}$`].map((p) => new RegExp(p));

function vitestOwnedFiles() {
  const pkg = JSON.parse(readFileSync(join(ROOT, 'hive', 'lib', 'package.json'), 'utf8'));
  const vitestRun = (pkg.scripts?.test || '').split('&&').find((cmd) => cmd.includes('vitest run'));
  if (!vitestRun) throw new Error('hive/lib/package.json test script has no `vitest run` step');
  // Paths there are relative to `--root ../..`, i.e. this repo root.
  return new Set(vitestRun.trim().split(/\s+/).filter((tok) => !tok.startsWith('-') && JS_EXT.test(tok)));
}

function walk(dir, inTestDir, out) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    // Node's glob does not descend into dot-directories either.
    if (entry.name.startsWith('.')) continue;
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      if (SKIP_DIRS.has(entry.name)) continue;
      walk(full, inTestDir || entry.name === 'test', out);
    } else if (entry.isFile() && JS_EXT.test(entry.name)) {
      if (inTestDir || NAME_PATTERNS.some((re) => re.test(entry.name))) out.push(full);
    }
  }
  return out;
}

const vitestOwned = vitestOwnedFiles();
const files = walk(ROOT, false, [])
  .map((f) => relative(ROOT, f).split(sep).join('/'))
  .filter((f) => !vitestOwned.has(f))
  .sort();

const args = process.argv.slice(2);
if (args.includes('--list')) {
  console.log(files.join('\n'));
  process.exit(0);
}

const concurrency = process.env.HIVE_TEST_CONCURRENCY || '4';
const flags = args.some((a) => a.startsWith('--test-concurrency')) ? args : [`--test-concurrency=${concurrency}`, ...args];
const result = spawnSync(process.execPath, ['--test', ...flags, ...files], { cwd: ROOT, stdio: 'inherit' });
process.exit(result.status ?? 1);
