/**
 * PANT-1651: plugin hooks fire in every Claude Code session, wherever it
 * starts. Outside a Hive project they must exit 0 and leave nothing behind
 * (no .pHive/ in $HOME or unrelated repos, no ~/.claude/hive, no chromadb
 * start). Inside a Hive project they still write to the project's state dir,
 * not to the directory the hook process started in.
 *
 * Covers item 1 (hooks no-op outside hive projects), item 2 (HIVE_HOME), and
 * item 3 (no chromadb attempt when chroma isn't installed).
 *
 * Run: node --test tests/hive-hooks/session-hooks.non-hive-noop.test.js
 */

'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const REPO_ROOT = path.join(__dirname, '..', '..');
const HOOKS = path.join(REPO_ROOT, 'hooks');
const CHROMA_SCRIPTS = path.join(REPO_ROOT, 'hive', 'scripts');

// Hooks registered in .claude-plugin/plugin.json, with a payload for each.
const AGENT_MISUSE_PAYLOAD = {
  tool_name: 'Agent',
  tool_input: {
    prompt: 'Implement story .pHive/epics/e/stories/s.yaml and run the development workflow for it.',
    description: 'developer working one step',
  },
};
const SESSION_HOOKS = [
  { script: 'stop-interrupt-capture.sh', payload: {} },
  { script: 'metrics-stop-dispatch.sh', payload: { transcript_path: '/nonexistent.jsonl' } },
  { script: 'check-agent-misuse.sh', payload: AGENT_MISUSE_PAYLOAD },
  { script: 'chromadb-session-start.sh', payload: { hook_event_name: 'SessionStart' } },
];

function mkTmp(prefix) {
  return fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), prefix)));
}

function listTree(root) {
  const out = [];
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      out.push(path.relative(root, full));
      if (entry.isDirectory()) walk(full);
    }
  };
  walk(root);
  return out.sort();
}

// A sandbox: fake HOME, a project dir, and a bin dir holding a `chroma` stub
// that records any invocation. Ambient Hive env is stripped.
function sandbox({ hive, withChroma = false }) {
  const home = mkTmp('pant1651-home-');
  const project = mkTmp('pant1651-proj-');
  const bin = mkTmp('pant1651-bin-');
  const marker = path.join(bin, 'chroma-was-run');
  if (hive) fs.writeFileSync(path.join(project, 'hive.config.yaml'), 'paths:\n  state_dir: .pHive\n');
  if (withChroma) {
    fs.writeFileSync(path.join(bin, 'chroma'), `#!/bin/sh\ntouch "${marker}"\n`, { mode: 0o755 });
  }
  const env = { ...process.env, HOME: home, CLAUDE_PROJECT_DIR: project, PATH: `${bin}:/usr/bin:/bin` };
  for (const k of ['HIVE_ROOT', 'HIVE_STATE_DIR', 'CONFIG_FILE', 'CONFIG', 'HIVE_HOME', 'HIVE_CHROMADB', 'CLAUDE_PLUGIN_ROOT']) {
    delete env[k];
  }
  const cleanup = () => {
    for (const d of [home, project, bin]) fs.rmSync(d, { recursive: true, force: true });
  };
  return { home, project, bin, marker, env, cleanup };
}

function runHook(script, payload, env, cwd) {
  const result = spawnSync('bash', [path.join(HOOKS, script)], {
    input: JSON.stringify(payload),
    encoding: 'utf8',
    cwd,
    env,
    timeout: 20000,
  });
  if (result.error) throw result.error;
  return result;
}

test('item 1: every session hook is a silent no-op in a non-hive folder', async (t) => {
  for (const { script, payload } of SESSION_HOOKS) {
    await t.test(script, (tt) => {
      const sb = sandbox({ hive: false, withChroma: true });
      tt.after(sb.cleanup);
      // Session started in the project folder itself (the reported leak).
      const result = runHook(script, payload, sb.env, sb.project);
      assert.equal(result.status, 0, `exit=${result.status} stderr=${result.stderr}`);
      assert.deepEqual(listTree(sb.project), [], `${script} wrote into the project dir`);
      assert.deepEqual(listTree(sb.home), [], `${script} wrote into HOME`);
      assert.equal(fs.existsSync(sb.marker), false, `${script} ran chroma`);
    });
  }
});

test('item 1: a non-hive session started in HOME leaves HOME untouched', (t) => {
  const sb = sandbox({ hive: false, withChroma: true });
  t.after(sb.cleanup);
  const env = { ...sb.env, CLAUDE_PROJECT_DIR: sb.home };
  for (const { script, payload } of SESSION_HOOKS) {
    const result = runHook(script, payload, env, sb.home);
    assert.equal(result.status, 0, `${script}: exit=${result.status} stderr=${result.stderr}`);
  }
  assert.deepEqual(listTree(sb.home), []);
  assert.equal(fs.existsSync(sb.marker), false);
});

test('item 1: the plugin repo\'s own hive.config.yaml does not make a session a hive project', (t) => {
  // CLAUDE_PROJECT_DIR unset: the project is $PWD, never the plugin dir.
  const sb = sandbox({ hive: false });
  t.after(sb.cleanup);
  const env = { ...sb.env };
  delete env.CLAUDE_PROJECT_DIR;
  const result = runHook('stop-interrupt-capture.sh', {}, env, sb.project);
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(listTree(sb.project), []);
});

test('item 1: check-agent-misuse does not block outside a hive project', (t) => {
  const sb = sandbox({ hive: false });
  t.after(sb.cleanup);
  const result = runHook('check-agent-misuse.sh', AGENT_MISUSE_PAYLOAD, sb.env, sb.project);
  assert.equal(result.status, 0, result.stderr);
});

test('item 1: inside a hive project hooks still work and write to its state dir', async (t) => {
  await t.test('stop-interrupt-capture writes <project>/.pHive/interrupts even from another cwd', (tt) => {
    const sb = sandbox({ hive: true });
    tt.after(sb.cleanup);
    const story = path.join(sb.project, '.pHive', 'epics', 'e', 'stories', 's.yaml');
    fs.mkdirSync(path.dirname(story), { recursive: true });
    fs.writeFileSync(story, 'id: s\nstatus: in_progress\n');
    const transcript = path.join(sb.bin, 'session.jsonl');
    fs.writeFileSync(transcript, `${JSON.stringify({ type: 'assistant', message: { content: [
      { type: 'tool_use', name: 'Edit', input: { file_path: story, new_string: 'status: in_progress' } },
    ] } })}\n`);
    // Hook process started in HOME, project elsewhere.
    const payload = { session_id: 'x', transcript_path: transcript };
    const result = runHook('stop-interrupt-capture.sh', payload, sb.env, sb.home);
    assert.equal(result.status, 0, result.stderr);
    const interrupts = path.join(sb.project, '.pHive', 'interrupts');
    assert.equal(fs.readdirSync(interrupts).filter((f) => f.endsWith('.yaml')).length, 1);
    assert.deepEqual(listTree(sb.home), [], 'nothing written into the start cwd');
  });

  await t.test('check-agent-misuse still blocks story-level misuse', (tt) => {
    const sb = sandbox({ hive: true });
    tt.after(sb.cleanup);
    const result = runHook('check-agent-misuse.sh', AGENT_MISUSE_PAYLOAD, sb.env, sb.project);
    assert.equal(result.status, 2, `expected BLOCK, got ${result.status} ${result.stderr}`);
  });

  await t.test('.pHive/hive.config.yaml alone also marks a hive project', (tt) => {
    const sb = sandbox({ hive: false });
    tt.after(sb.cleanup);
    fs.mkdirSync(path.join(sb.project, '.pHive'));
    fs.writeFileSync(path.join(sb.project, '.pHive', 'hive.config.yaml'), 'paths:\n  state_dir: .pHive\n');
    const result = runHook('check-agent-misuse.sh', AGENT_MISUSE_PAYLOAD, sb.env, sb.project);
    assert.equal(result.status, 2, `expected BLOCK, got ${result.status} ${result.stderr}`);
  });
});

test('item 3: no chromadb attempt when chroma is not installed', async (t) => {
  await t.test('SessionStart hook in a hive project without chroma: exit 0, no files', (tt) => {
    const sb = sandbox({ hive: true, withChroma: false });
    tt.after(sb.cleanup);
    const result = runHook('chromadb-session-start.sh', {}, sb.env, sb.project);
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(listTree(sb.home), []);
    assert.deepEqual(listTree(sb.project), ['hive.config.yaml']);
  });

  await t.test('HIVE_CHROMADB=off skips even with chroma installed', (tt) => {
    const sb = sandbox({ hive: true, withChroma: true });
    tt.after(sb.cleanup);
    const result = runHook('chromadb-session-start.sh', {}, { ...sb.env, HIVE_CHROMADB: 'off' }, sb.project);
    assert.equal(result.status, 0, result.stderr);
    assert.equal(fs.existsSync(sb.marker), false);
  });

  await t.test('chromadb-start.sh without chroma creates no state dir', (tt) => {
    const sb = sandbox({ hive: true, withChroma: false });
    tt.after(sb.cleanup);
    const hiveHome = path.join(sb.home, 'state');
    const result = spawnSync('bash', [path.join(CHROMA_SCRIPTS, 'chromadb-start.sh')], {
      encoding: 'utf8', env: { ...sb.env, HIVE_HOME: hiveHome }, cwd: sb.project, timeout: 20000,
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(fs.existsSync(hiveHome), false);
    assert.deepEqual(listTree(sb.home), []);
  });
});

test('item 2: chromadb scripts use HIVE_HOME instead of ~/.claude/hive', (t) => {
  const sb = sandbox({ hive: true });
  t.after(sb.cleanup);
  const hiveHome = mkTmp('pant1651-hivehome-');
  t.after(() => fs.rmSync(hiveHome, { recursive: true, force: true }));
  fs.writeFileSync(path.join(hiveHome, 'chromadb.lock'), '');

  const result = spawnSync('bash', [path.join(CHROMA_SCRIPTS, 'chromadb-status.sh')], {
    encoding: 'utf8', env: { ...sb.env, HIVE_HOME: hiveHome }, timeout: 20000,
  });
  assert.equal(result.stdout.trim(), 'stale-lockfile');

  const defaultResult = spawnSync('bash', [path.join(CHROMA_SCRIPTS, 'chromadb-status.sh')], {
    encoding: 'utf8', env: sb.env, timeout: 20000,
  });
  assert.equal(defaultResult.stdout.trim(), 'stopped', 'default HOME/.claude/hive has no lock');
});
