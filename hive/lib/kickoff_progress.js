// hive/lib/kickoff_progress.js
//
// JS twin of hive/lib/kickoff_progress.py (PANT-2120): the run-scoped record
// of headless kickoff phases a run has already finished, keyed by HIVE_RUN_ID.
// See the Python module's docstring and kickoff-protocol.md's "Run-scoped
// progress" section for why it exists and how a skill uses it.

import fs from 'node:fs';
import path from 'node:path';

import { readYaml, writeYaml } from './question_gateway.js';

export const RUN_ID_ENV = 'HIVE_RUN_ID';
const DEFAULT_PROGRESS_PATH = path.join(process.cwd(), '.pHive', 'kickoff', 'progress.yaml');

export function currentRunId(env = process.env) {
  const value = String(env[RUN_ID_ENV] ?? '').trim();
  return value || null;
}

function resolvePath(progressPath) {
  return progressPath ?? DEFAULT_PROGRESS_PATH;
}

/** The record for runId (default: $HIVE_RUN_ID), or null when there is no run id, no file, or another run's file. */
export function readProgress({ runId, progressPath } = {}) {
  const id = runId ?? currentRunId();
  if (!id) return null;
  const data = readYaml(resolvePath(progressPath));
  if (!data || data.run_id !== id) return null;
  return {
    run_id: id,
    completed_phases: Array.isArray(data.completed_phases) ? data.completed_phases.map(String) : [],
    results: data.results && typeof data.results === 'object' && !Array.isArray(data.results) ? { ...data.results } : {},
  };
}

export function isPhaseDone(phase, { runId, progressPath } = {}) {
  const progress = readProgress({ runId, progressPath });
  return progress !== null && progress.completed_phases.includes(phase);
}

export function phaseResult(phase, { runId, progressPath } = {}) {
  const progress = readProgress({ runId, progressPath });
  return progress ? progress.results[phase] ?? null : null;
}

/**
 * Record phase as finished for this run. Call it only AFTER the phase's answers
 * are persisted to their real destination. Another run's record is replaced,
 * not merged. Returns false (and writes nothing) when there is no run id.
 */
export function markPhaseDone(phase, { result, runId, progressPath } = {}) {
  const id = runId ?? currentRunId();
  if (!id) return false;
  const file = resolvePath(progressPath);
  const progress = readProgress({ runId: id, progressPath: file }) ?? { run_id: id, completed_phases: [], results: {} };
  if (!progress.completed_phases.includes(phase)) progress.completed_phases.push(phase);
  if (result !== undefined && result !== null) progress.results[phase] = result;
  const record = { run_id: id, completed_phases: progress.completed_phases };
  if (Object.keys(progress.results).length) record.results = progress.results;
  const tmp = `${file}.${process.pid}.tmp`;
  writeYaml(tmp, record);
  fs.renameSync(tmp, file);
  return true;
}
