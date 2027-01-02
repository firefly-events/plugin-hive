// #361: an agent that stopped without reporting is never "completed".
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { pollTaskUntilTerminal, writeMulticaRunEpisode } from '../hive/lib/multica-story-dispatch/episode-sync.mjs';

// `marker` is there from the start; `late` appears together with the server's final status.
async function poll(t, { marker, late, finalStatus = 'completed', taskIds = ['t1', 't1'] }) {
  const stateDir = await fs.mkdtemp(path.join(os.tmpdir(), 'hive-unknown-'));
  const file = path.join(stateDir, 'agent-complete', 'a1', 'complete.json');
  await fs.mkdir(path.dirname(file), { recursive: true });
  const write = (verdict) => fs.writeFile(file, JSON.stringify({ agent_id: 'a1', verdict }));
  if (marker) await write(marker);
  let polls = 0;
  const server = http.createServer(async (req, res) => {
    res.setHeader('content-type', 'application/json');
    if (req.url.includes('/messages')) return res.end('[]');
    if (req.url.includes('/active-task')) {
      polls += 1;
      if (polls === 2 && late) await write(late);
    }
    const task = { id: taskIds[polls > 1 ? 1 : 0], agent_id: 'a1', status: polls > 1 ? finalStatus : 'running' };
    return res.end(JSON.stringify(req.url.includes('/task-runs') ? [task] : task));
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  t.after(async () => {
    server.close();
    await fs.rm(stateDir, { recursive: true, force: true });
  });
  const result = await pollTaskUntilTerminal({
    serverUrl: `http://127.0.0.1:${server.address().port}`,
    token: 'x', workspaceId: 'w', issueUuid: 'i', pollIntervalMs: 5, maxWallClockMs: 5000, stateDir,
  });
  return { result, stateDir };
}

for (const [name, options, expected] of [
  ['unknown, then the server says completed', { marker: 'unknown' }, 'unknown'],
  ['unknown arrives together with the server status', { late: 'unknown' }, 'unknown'],
  ['failure arrives together with the server status', { late: 'failure' }, 'failed'],
  ['success arrives together with the server status', { late: 'success' }, 'completed'],
  ['unknown, then the server says failed', { marker: 'unknown', finalStatus: 'failed' }, 'failed'],
  ['unknown belonged to an earlier task', { marker: 'unknown', taskIds: ['t0', 't1'] }, 'completed'],
  ['failure', { marker: 'failure' }, 'failed'],
  ['no marker: the server decides', {}, 'completed'],
]) {
  test(`${name}: ${expected}`, async (t) => {
    const { result } = await poll(t, options);
    assert.equal(result.status, expected);
  });
}

test('an unknown result is not written as a passed episode', async (t) => {
  const { result, stateDir } = await poll(t, { marker: 'unknown' });
  const episode = await writeMulticaRunEpisode({
    hiveStateDir: stateDir, epicHandle: 'e', storyId: 's', issueUuid: 'i', identifier: 'X-1', terminal: result,
  });
  const text = await fs.readFile(episode.markerPath, 'utf8');
  assert.match(text, /^status: failed$/m);
  assert.match(text, /without reporting/);
});
