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
  // A session's transcript. By default it is the one that started story e1/s1.
  const startsStory = { name: 'Edit', input: { file_path: path.join(state, 'epics/e1/stories/s1.yaml'), old_string: 'status: pending', new_string: 'status: in_progress' } };
  const session = (id, toolUses = [startsStory]) => {
    const transcript = path.join(root, `${id}.jsonl`);
    const lines = [{ type: 'mode' }, { type: 'user', message: { content: 'go' } },
      ...toolUses.map((use) => ({ type: 'assistant', message: { content: [{ type: 'tool_use', ...use }] } }))];
    fs.writeFileSync(transcript, `${lines.map((l) => JSON.stringify(l)).join('\n')}\nnot json\n`);
    return { session_id: id, transcript_path: transcript };
  };
  const stop = (payload, from = dir, extra = {}) => {
    const r = spawnSync('bash', [HOOK], { input: JSON.stringify(payload), encoding: 'utf8', cwd: from, env: { ...env, CLAUDE_PROJECT_DIR: from, ...extra }, timeout: 20000 });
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

test('an idle second session does not record a story another session is running', (t) => {
  const p = project(t);
  const file = p.story('in_progress');
  const looks = [
    { name: 'Read', input: { file_path: file } },
    { name: 'Bash', input: { command: `cat ${file}` } },
    { name: 'Bash', input: { command: `grep -n in_progress ${file} 2>/dev/null` } },
    { name: 'Bash', input: { command: `grep -rn "status: in_progress" .pHive/epics | grep s1 > found.txt 2>&1` } },
    { name: 'Bash', input: { command: `grep -c in_progress ${file} && sed -i 's/a/b/' notes.md` } },
    { name: 'Bash', input: { command: `sed -n '/in_progress/p' ${file}` } },
    { name: 'TodoWrite', input: { todos: [{ content: 'look at s1', status: 'in_progress' }] } },
    { name: 'Edit', input: { file_path: file, old_string: 'title: T', new_string: 'title: Better' } },
    { name: 'Edit', input: { file_path: file.replace('s1.yaml', 's11.yaml'), new_string: 'status: in_progress' } },
    { name: 'Bash', input: { command: 'sed -i s/pending/in_progress/ .pHive/epics/e1/stories/s1-b.yaml' } },
  ];
  p.stop(p.session('b', looks));
  assert.deepEqual(p.records(), []);
  p.stop(p.session('a'));
  p.stop(p.session('b', looks));
  const found = p.records();
  assert.equal(found.length, 1);
  assert.match(found[0], /^session_id: "a"$/m);
});

test('a story started from a shell command is recorded too', (t) => {
  for (const command of [
    'for s in s1 s2; do sed -i "s/^status: .*/status: in_progress/" .pHive/epics/e1/stories/$s.yaml; done',
    "sed -E -i.bak 's/pending/in_progress/' .pHive/epics/e1/stories/s1.yaml",
    "perl -pi -e 's/pending/in_progress/' .pHive/epics/e1/stories/s1.yaml",
    `yq -i '.status = "in_progress"' .pHive/epics/e1/stories/s1.yaml`,
    "sed 's/pending/in_progress/' s1.yaml > new.yaml && mv new.yaml s1.yaml",
    'cat > ".pHive/epics/e1/stories/s1.yaml" <<EOF\nid: s1\nstatus: in_progress\nEOF',
    `python3 - <<'E'\np = Path('stories/s1.yaml')\np.write_text(p.read_text().replace('pending', 'in_progress'))\nE`,
  ]) {
    const p = project(t);
    p.story('in_progress');
    p.stop(p.session('a', [{ name: 'Bash', input: { command } }]));
    assert.equal(p.records().length, 1, command);
  }
});

test('once the story has ended, any session clears the record', (t) => {
  for (const end of [(p) => p.story('complete'), (p) => p.marker('multica-run', 'passed'), (p) => p.marker('multica-run', 'cancelled'), (p) => p.marker('integrate', 'completed'), (p) => fs.rmSync(path.join(p.state, 'epics/e1/stories/s1.yaml'))]) {
    const p = project(t);
    p.story('in_progress');
    p.stop(p.session('a'));
    const notOurs = p.write('interrupts/notes.yaml', 'active_epic: "e1"\nactive_story: "s1"\n');
    assert.equal(p.records().length, 2);
    end(p);
    p.stop(p.session('b', []));
    assert.deepEqual(fs.readdirSync(path.join(p.state, 'interrupts')), ['notes.yaml']);
    assert.ok(fs.existsSync(notOurs));
  }
});

test('a session started in a subfolder records in the project, up to the Git root', (t) => {
  const p = project(t);
  const sub = path.join(p.dir, 'packages', 'app');
  fs.mkdirSync(sub, { recursive: true });
  p.story('in_progress');
  p.stop(p.session('a'), sub);
  assert.deepEqual(p.records(), [], 'not a Git repository: no looking upwards');
  fs.mkdirSync(path.join(p.dir, '.git'));
  p.stop(p.session('a'), sub);
  assert.equal(p.records().length, 1);
  assert.deepEqual(fs.readdirSync(sub), []);
});

test('HIVE_ROOT names the project when the session started elsewhere', (t) => {
  const p = project(t);
  const elsewhere = path.join(path.dirname(p.dir), 'elsewhere');
  fs.mkdirSync(elsewhere);
  p.story('in_progress');
  p.stop(p.session('a'), elsewhere);
  assert.deepEqual(p.records(), []);
  p.stop(p.session('a'), elsewhere, { HIVE_ROOT: p.dir });
  assert.equal(p.records().length, 1);
  p.marker('integrate', 'completed');
  p.stop(p.session('b', []), elsewhere, { HIVE_ROOT: path.join(__dirname, '..', '..') });
  assert.equal(p.records().length, 1, 'the plugin folder itself is not the project');
  assert.deepEqual(fs.readdirSync(elsewhere), []);
});

test('a repository inside a Hive project is not that project', (t) => {
  const p = project(t);
  const inner = path.join(p.dir, 'vendor', 'other');
  fs.mkdirSync(path.join(inner, '.git'), { recursive: true });
  fs.mkdirSync(path.join(p.dir, '.git'));
  p.story('in_progress');
  p.stop(p.session('a'), inner);
  assert.deepEqual(p.records(), []);
});

test('agents still running in the background are not an interruption', (t) => {
  const p = project(t);
  p.story('in_progress');
  p.stop({ ...p.session('a'), background_tasks: [{ id: 'x', type: 'subagent', status: 'running' }] });
  assert.deepEqual(p.records(), []);
});

test('no readable transcript, or an empty payload: nothing is written', (t) => {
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
