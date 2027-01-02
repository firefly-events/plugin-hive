/**
 * #362: the Stop hook runs at the end of every turn. It may leave a file only
 * when this session stopped with a story still running.
 *
 * Run: node --test tests/hive-hooks/stop-interrupt-capture.behavior.test.js
 */

'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const HOOK = path.join(__dirname, '..', '..', 'hooks', 'stop-interrupt-capture.sh');

function project(t, { config = 'paths:\n  state_dir: .pHive\n', stateDir = '.pHive' } = {}) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'hive-stop-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const dir = path.join(root, 'project');
  const home = path.join(root, 'home');
  fs.mkdirSync(dir);
  fs.mkdirSync(home);
  if (config !== null) fs.writeFileSync(path.join(dir, 'hive.config.yaml'), config);
  const env = { ...process.env, HOME: home, CLAUDE_PROJECT_DIR: dir };
  for (const k of ['HIVE_ROOT', 'HIVE_STATE_DIR', 'CONFIG_FILE', 'CONFIG', 'CLAUDE_PLUGIN_ROOT']) delete env[k];
  const state = path.join(dir, stateDir);

  const write = (rel, text) => {
    const file = path.join(state, rel);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
    return file;
  };
  const story = (status, { epic = 'e1', id = 's1' } = {}) =>
    write(`epics/${epic}/stories/${id}.yaml`, `id: ${id}\ntitle: T\nstatus: ${status}\nsteps:\n  - id: implement\n  - id: integrate\n`);
  const marker = (step, status) =>
    write(`episodes/e1/s1/${step}.yaml`, `step_id: ${step}\nstatus: ${status}\n`);
  const session = (id, startedAt = new Date(Date.now() - 60_000)) => {
    const transcript = path.join(root, `${id}.jsonl`);
    fs.writeFileSync(transcript, `{"type":"mode"}\n{"type":"user","timestamp":"${startedAt.toISOString()}"}\n`);
    return { session_id: id, transcript_path: transcript };
  };
  const stop = (payload) => {
    const r = spawnSync('bash', [HOOK], { input: JSON.stringify(payload), encoding: 'utf8', cwd: dir, env, timeout: 20000 });
    assert.equal(r.status, 0, r.stderr);
    return r;
  };
  const records = () => {
    const d = path.join(state, 'interrupts');
    return fs.existsSync(d) ? fs.readdirSync(d).map((f) => fs.readFileSync(path.join(d, f), 'utf8')) : [];
  };
  return { dir, state, write, story, marker, session, stop, records };
}

test('no hive.config.yaml: nothing is written', (t) => {
  const p = project(t, { config: null });
  p.stop(p.session('a'));
  assert.deepEqual(fs.readdirSync(p.dir), []);
});

test('a Hive project with nothing running: nothing is written, not even a folder', (t) => {
  const p = project(t);
  p.stop(p.session('a'));
  assert.deepEqual(fs.readdirSync(p.dir), ['hive.config.yaml']);
});

test('stories that are not running leave no record', (t) => {
  for (const status of ['pending', 'in_review', 'complete', 'shipped', 'blocked']) {
    const p = project(t);
    p.story(status);
    p.stop(p.session('a'));
    assert.deepEqual(p.records(), [], status);
  }
});

test('a running story is recorded once, by name, however many turns follow', (t) => {
  const p = project(t);
  p.story('in_progress');
  const s = p.session('a');
  p.stop(s);
  p.stop(s);
  const found = p.records();
  assert.equal(found.length, 1);
  assert.match(found[0], /^interruption_type: forced_stop$/m);
  assert.match(found[0], /^active_epic: "e1"$/m);
  assert.match(found[0], /^active_story: "s1"$/m);
});

test('execute finished or failed the story: it is not running, though status stays in_progress', (t) => {
  for (const [step, status] of [['integrate', 'completed'], ['implement', 'failed'], ['review', 'escalated']]) {
    const p = project(t);
    p.story('in_progress');
    p.marker(step, status);
    p.stop(p.session('a'));
    assert.deepEqual(p.records(), [], `${step}=${status}`);
  }
});

test('the record goes away when the same session finishes the story', (t) => {
  const p = project(t);
  p.story('in_progress');
  const s = p.session('a');
  p.stop(s);
  assert.equal(p.records().length, 1);
  p.marker('integrate', 'completed');
  p.stop(s);
  assert.deepEqual(p.records(), []);
});

test('another session leaves the record of an interrupted one alone and adds none', (t) => {
  const p = project(t);
  const file = p.story('in_progress');
  p.stop(p.session('a'));
  const old = new Date(Date.now() - 3_600_000);
  fs.utimesSync(file, old, old);
  p.stop(p.session('b'));
  const found = p.records();
  assert.equal(found.length, 1);
  assert.match(found[0], /^session_id: "a"$/m);
});

test('agents still running in the background are not an interruption', (t) => {
  const p = project(t);
  p.story('in_progress');
  p.stop({ ...p.session('a'), background_tasks: [{ id: 'x', type: 'subagent', status: 'running' }] });
  assert.deepEqual(p.records(), []);
});

test('no readable session start, or an empty payload: nothing is written', (t) => {
  const p = project(t);
  p.story('in_progress');
  p.stop({});
  p.stop({ session_id: 'a', transcript_path: '/nonexistent.jsonl' });
  assert.deepEqual(p.records(), []);
});

test('a relocated state dir is honoured', (t) => {
  const p = project(t, { config: 'paths:\n  state_dir: work/hive\n', stateDir: 'work/hive' });
  p.story('in_progress');
  p.stop(p.session('a'));
  assert.equal(p.records().length, 1);
  assert.equal(fs.existsSync(path.join(p.dir, '.pHive')), false);
});
