/**
 * kickoff_progress.test.mjs — PANT-2120: JS twin of kickoff_progress_test.py.
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { currentRunId, isPhaseDone, markPhaseDone, phaseResult, readProgress } from '../kickoff_progress.js';

describe('kickoff_progress', () => {
  let tmp;
  let progressPath;

  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'kickoff-progress-'));
    progressPath = path.join(tmp, '.pHive', 'kickoff', 'progress.yaml');
  });

  afterEach(() => {
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it('reads the run id from HIVE_RUN_ID; blank means none', () => {
    expect(currentRunId({ HIVE_RUN_ID: 'run-1' })).toBe('run-1');
    expect(currentRunId({ HIVE_RUN_ID: ' ' })).toBeNull();
    expect(currentRunId({})).toBeNull();
  });

  it('counts a marked phase as done for the same run only', () => {
    expect(isPhaseDone('1a', { runId: 'run-1', progressPath })).toBe(false);
    expect(markPhaseDone('1a', { runId: 'run-1', progressPath })).toBe(true);
    expect(isPhaseDone('1a', { runId: 'run-1', progressPath })).toBe(true);
    expect(isPhaseDone('1b', { runId: 'run-1', progressPath })).toBe(false);
    expect(isPhaseDone('1a', { runId: 'run-2', progressPath })).toBe(false);
  });

  it('replaces another run\'s record and stays idempotent', () => {
    markPhaseDone('1a', { runId: 'run-1', progressPath });
    markPhaseDone('1b', { runId: 'run-2', progressPath });
    markPhaseDone('1b', { runId: 'run-2', progressPath });
    markPhaseDone('scenario-detect', { runId: 'run-2', progressPath, result: 'brownfield' });
    expect(readProgress({ runId: 'run-2', progressPath })).toEqual({
      run_id: 'run-2',
      completed_phases: ['1b', 'scenario-detect'],
      results: { 'scenario-detect': 'brownfield' },
    });
    expect(readProgress({ runId: 'run-1', progressPath })).toBeNull();
    expect(phaseResult('scenario-detect', { runId: 'run-2', progressPath })).toBe('brownfield');
  });

  it('records nothing without a run id', () => {
    expect(markPhaseDone('1a', { runId: '', progressPath })).toBe(false);
    expect(fs.existsSync(progressPath)).toBe(false);
  });
});
