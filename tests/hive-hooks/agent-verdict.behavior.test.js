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

function project(t, { hive = true, extraPath = '' } = {}) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'hive-verdict-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = path.join(root, 'project');
  fs.mkdirSync(dir);
  if (hive) fs.writeFileSync(path.join(dir, 'hive.config.yaml'), 'paths:\n  state_dir: .pHive\n');
  const env = { ...process.env, HOME: root, CLAUDE_PROJECT_DIR: dir };
  for (const k of ['HIVE_ROOT', 'HIVE_STATE_DIR', 'CONFIG_FILE', 'CLAUDE_PLUGIN_ROOT', 'CLAUDE_EFFORT']) delete env[k];
  if (extraPath) env.PATH = `${extraPath}${path.delimiter}${env.PATH}`;
  let start = dir;
  const from = (folder) => { start = folder; };
  const run = (script, args = [], input = '') => {
    const r = spawnSync('bash', [path.join(HOOKS, script), ...args], { input, encoding: 'utf8', cwd: start, env: { ...env, CLAUDE_PROJECT_DIR: start }, timeout: 20000 });
    assert.equal(r.status, 0, r.stderr);
  };
  // Entries: a string is a command that ran and worked; { command, error } one
  // that failed or was denied; { command, output } one with its own output;
  // { user } a new message. write-task-status.sh prints "Recorded: <verdict>".
  const transcript = (id, entries) => {
    const file = path.join(root, `agent-${id}.jsonl`);
    const lines = [{ type: 'user', message: { role: 'user', content: 'do the task' } }];
    entries.forEach((entry, i) => {
      if (entry.raw) return lines.push(entry.raw);
      if (entry.user !== undefined) return lines.push({ type: 'user', isMeta: entry.isMeta, message: { role: 'user', content: entry.user } });
      const command = typeof entry === 'string' ? entry : entry.command;
      const said = /(success|failure)"?\s*$/.exec(command);
      const output = entry.error || entry.output || (said ? `Recorded: ${said[1]}` : 'ok');
      lines.push({ type: 'assistant', message: { content: [{ type: 'tool_use', id: `tool-${i}`, name: 'Bash', input: { command } }] } });
      if (entry.noResult) return undefined;
      return lines.push({ type: 'user', message: { role: 'user', content: [
        { type: 'tool_result', tool_use_id: `tool-${i}`, content: output, ...(entry.error ? { is_error: true } : {}) },
      ] } });
    });
    fs.writeFileSync(file, `${lines.map((l) => JSON.stringify(l)).join('\n')}\nnot json\n`);
    return file;
  };
  const stop = (id, file, message = '') => run('notify-agent-complete.sh', [], JSON.stringify({
    agent_id: id, cwd: dir, agent_transcript_path: file, last_assistant_message: message,
  }));
  const record = (id) => JSON.parse(fs.readFileSync(path.join(dir, '.pHive', 'agent-complete', id, 'complete.json'), 'utf8'));
  return { dir, from, run, transcript, stop, record };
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

const REPORT = (verdict) => `bash "${WRITER}" ${verdict}`;
const verdictOf = (t, entries) => {
  const p = project(t);
  p.stop('a', p.transcript('a', entries));
  return p.record('a').verdict;
};

test('each way of writing the report command counts', (t) => {
  for (const command of [
    `bash "${WRITER}" success`, `bash ${WRITER} success`, `bash '${WRITER}' success`, `"${WRITER}" success`, `  bash "${WRITER}"  success \n`,
    'bash "${CLAUDE_PLUGIN_ROOT}/hooks/write-task-status.sh" success', 'bash $CLAUDE_PLUGIN_ROOT/hooks/write-task-status.sh success',
    'bash "/opt/my plugins/hive/hooks/write-task-status.sh" success',
  ]) assert.equal(verdictOf(t, [command]), 'success', command);
});

test('a report counts only when it is the whole command', (t) => {
  for (const command of [
    `npm test && ${REPORT('success')}`,
    `npm test; ${REPORT('success')}`,
    `if npm test; then ${REPORT('success')}; else ${REPORT('failure')}; fi`,
    `${REPORT('failure')} || ${REPORT('success')}`,
    `${REPORT('success')} && rm -rf build`,
    `${REPORT('success')}\nnpm test`,
    `grep -rn "write-task-status.sh success" .`,
    `git commit -m "call write-task-status.sh success"`,
    `echo ${REPORT('success')}`,
    `bash "$(npm test)/hooks/write-task-status.sh" success`,
    `bash "${WRITER}" successful`,
  ]) {
    assert.equal(verdictOf(t, [{ command, output: 'Recorded: success' }]), 'unknown', command);
  }
});

test('a report that failed, was denied or never returned does not count', (t) => {
  assert.equal(verdictOf(t, [{ command: REPORT('success'), error: 'Permission to use Bash has been denied.' }]), 'unknown');
  assert.equal(verdictOf(t, [{ command: REPORT('success'), error: 'Exit code 127\nNo such file' }]), 'unknown');
  assert.equal(verdictOf(t, [{ command: REPORT('success'), noResult: true }]), 'unknown');
  assert.equal(verdictOf(t, [{ command: REPORT('success'), output: 'Command running in background with ID: x' }]), 'unknown');
});

test('a later attempt to report that does not count leaves no older verdict standing', (t) => {
  assert.equal(verdictOf(t, [REPORT('success'), { command: REPORT('failure'), error: 'denied' }]), 'unknown');
  assert.equal(verdictOf(t, [REPORT('success'), { command: `npm test || ${REPORT('failure')}`, error: 'Exit code 1' }]), 'unknown');
});

test('a resumed agent has to report again', (t) => {
  for (const user of ['Now fix the other bug', [{ type: 'text', text: 'Now fix the other bug' }]]) {
    assert.equal(verdictOf(t, [REPORT('success'), { user }]), 'unknown');
    assert.equal(verdictOf(t, [REPORT('success'), { user }, 'npm test']), 'unknown');
    assert.equal(verdictOf(t, [REPORT('success'), { user }, REPORT('failure')]), 'failure');
  }
});

test('a forked agent does not inherit the verdict of its parent', (t) => {
  // A fork starts with the last tool result of its parent and its own task in one message.
  const forked = { user: [
    { type: 'tool_result', tool_use_id: 'tool-0', content: 'Recorded: success' },
    { type: 'text', text: 'You are a fork. Your task: ...' },
  ] };
  const fork = { raw: { type: 'fork-context-ref', parentSessionId: 's', contextLength: 9 } };
  assert.equal(verdictOf(t, [{ command: REPORT('success'), noResult: true }, forked, 'npm test']), 'unknown');
  assert.equal(verdictOf(t, [REPORT('success'), fork, 'npm test']), 'unknown');
  assert.equal(verdictOf(t, [fork, forked, REPORT('success')]), 'success');
});

test('without a working python3 the record and the log say why it is unknown', (t) => {
  const bin = fs.mkdtempSync(path.join(os.tmpdir(), 'hive-nopython-'));
  t.after(() => fs.rmSync(bin, { recursive: true, force: true }));
  fs.writeFileSync(path.join(bin, 'python3'), '#!/bin/sh\nexit 127\n', { mode: 0o755 });
  const p = project(t, { extraPath: bin });
  p.stop('a', p.transcript('a', [REPORT('success')]));
  assert.equal(p.record('a').verdict, 'unknown');
  assert.equal(p.record('a').verdict_source, 'python3_unavailable');
  const log = fs.readFileSync(path.join(p.dir, '.pHive', 'agent-complete', 'anomalies.log'), 'utf8');
  assert.match(log, /agent a: .*python3/);
});

test('an agent in a subfolder is recorded in the project', (t) => {
  const p = project(t);
  const sub = path.join(p.dir, 'packages', 'app');
  fs.mkdirSync(sub, { recursive: true });
  fs.mkdirSync(path.join(p.dir, '.git'));
  p.from(sub);
  p.stop('a', p.transcript('a', [REPORT('success')]));
  p.run('effort-gate.sh');
  assert.equal(p.record('a').verdict, 'success');
  assert.ok(fs.existsSync(path.join(p.dir, '.pHive', 'session-effort.txt')));
  assert.deepEqual(fs.readdirSync(sub), []);
});

test('every copy of the instructions tells agents to report in a command of its own', () => {
  const root = path.join(__dirname, '..', '..');
  const block = (file) => /## Completion Contract\n[\s\S]*?\n```/.exec(fs.readFileSync(path.join(root, file), 'utf8'))[0];
  const canonical = block('hive/references/completion-contract.md');
  assert.match(canonical, /separate command/);
  assert.match(canonical, /after you have read the results/);
  for (const file of ['skills/hive/skills/agent-spawn/SKILL.md', 'skills/execute/references/team-execution.md']) {
    assert.equal(block(file), canonical, file);
  }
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
