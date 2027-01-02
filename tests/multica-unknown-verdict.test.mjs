// #361: an agent that stopped without reporting is not "failed" and not "done".
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { pollTaskUntilTerminal } from '../hive/lib/multica-story-dispatch/episode-sync.mjs';

for (const [verdict, expected] of [['unknown', 'completed'], ['failure', 'failed']]) {
  test(`marker verdict ${verdict}: the task ends as ${expected}`, async (t) => {
    const stateDir = await fs.mkdtemp(path.join(os.tmpdir(), 'hive-unknown-'));
    const marker = path.join(stateDir, 'agent-complete', 'a1', 'complete.json');
    await fs.mkdir(path.dirname(marker), { recursive: true });
    await fs.writeFile(marker, JSON.stringify({ agent_id: 'a1', verdict }));
    let polls = 0;
    const server = http.createServer((req, res) => {
      res.setHeader('content-type', 'application/json');
      if (req.url.includes('/messages')) return res.end('[]');
      if (req.url.includes('/active-task')) polls += 1;
      const status = polls > 1 ? 'completed' : 'running';
      const task = { id: 't1', agent_id: 'a1', status };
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
    assert.equal(result.status, expected);
  });
}
