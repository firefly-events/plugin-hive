/**
 * #361: how an agent finished is decided by that agent alone.
 * #362: session hooks leave nothing in projects that don't use Hive.
 *
 * Run: node --test tests/hive-hooks/agent-verdict.behavior.test.js
 */

'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const HOOKS = path.join(__dirname, '..', '..', 'hooks');
const WRITER = path.join(HOOKS, 'write-task-status.sh');

function project(t, { hive = true } = {}) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'hive-verdict-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = path.join(root, 'project');
  fs.mkdirSync(dir);
  if (hive) fs.writeFileSync(path.join(dir, 'hive.config.yaml'), 'paths:\n  state_dir: .pHive\n');
  const env = { ...process.env, HOME: root, CLAUDE_PROJECT_DIR: dir };
  for (const k of ['HIVE_ROOT', 'HIVE_STATE_DIR', 'CONFIG_FILE', 'CLAUDE_PLUGIN_ROOT', 'CLAUDE_EFFORT']) delete env[k];
  const run = (script, args = [], input = '') => {
    const r = spawnSync('bash', [path.join(HOOKS, script), ...args], { input, encoding: 'utf8', cwd: dir, env, timeout: 20000 });
    assert.equal(r.status, 0, r.stderr);
  };
  const transcript = (id, commands) => {
    const file = path.join(root, `agent-${id}.jsonl`);
    const lines = commands.map((command) => JSON.stringify({
      type: 'assistant',
      message: { content: [{ type: 'tool_use', name: 'Bash', input: { command } }] },
    }));
    fs.writeFileSync(file, `${lines.join('\n')}\nnot json\n`);
    return file;
  };
  const stop = (id, file, message = '') => run('notify-agent-complete.sh', [], JSON.stringify({
    agent_id: id, cwd: dir, agent_transcript_path: file, last_assistant_message: message,
  }));
  const record = (id) => JSON.parse(fs.readFileSync(path.join(dir, '.pHive', 'agent-complete', id, 'complete.json'), 'utf8'));
  return { dir, run, transcript, stop, record };
}

test('a stale success never decides the next agent', (t) => {
  const p = project(t);
  p.run('write-task-status.sh', ['success']);
  fs.writeFileSync(path.join(p.dir, '.hive-task-status.json'), '{"status":"success"}');
  p.stop('two', p.transcript('two', ['npm test']), 'I could not finish, 3 tests fail');
  assert.equal(p.record('two').verdict, 'unknown');
  assert.equal(p.record('two').verdict_source, 'not_reported');
});

test('agents at work in one folder each keep their own verdict', (t) => {
  const p = project(t);
  const one = p.transcript('one', [`bash "${WRITER}" success`]);
  const two = p.transcript('two', [`bash "${WRITER}" failure`]);
  const three = p.transcript('three', ['ls']);
  p.run('write-task-status.sh', ['success']);
  p.run('write-task-status.sh', ['failure']);
  p.stop('one', one);
  p.stop('two', two);
  p.stop('three', three);
  assert.deepEqual(['one', 'two', 'three'].map((id) => p.record(id).verdict), ['success', 'failure', 'unknown']);
});

test('the last report wins', (t) => {
  const p = project(t);
  p.stop('a', p.transcript('a', [`bash "${WRITER}" failure`, 'npm test', `bash '${WRITER}' success`]));
  assert.equal(p.record('a').verdict, 'success');
});

test('an unreadable transcript is unknown', (t) => {
  const p = project(t);
  p.stop('a', '/nonexistent.jsonl');
  p.stop('b', '');
  assert.equal(p.record('a').verdict, 'unknown');
  assert.equal(p.record('b').verdict, 'unknown');
});

test('reporting leaves no file in the project', (t) => {
  const p = project(t);
  p.run('write-task-status.sh', ['success']);
  assert.deepEqual(fs.readdirSync(p.dir), ['hive.config.yaml']);
});

test('no hive.config.yaml: no session hook writes anything', (t) => {
  const p = project(t, { hive: false });
  p.stop('a', p.transcript('a', [`bash "${WRITER}" success`]));
  p.run('effort-gate.sh');
  p.run('stop-interrupt-capture.sh', [], '{}');
  assert.deepEqual(fs.readdirSync(p.dir), []);
});
