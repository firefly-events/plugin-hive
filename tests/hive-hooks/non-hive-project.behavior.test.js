/**
 * PANT-5026: a session in a project that never ran kickoff (no
 * hive.config.yaml) leaves `git status` unchanged, whatever the plugin's hooks
 * do on each turn.
 *
 * Every hook the plugin registers is run with the payload of a busy turn, with
 * and without CLAUDE_PROJECT_DIR. A `yq` stub on PATH makes sure the hooks can
 * read YAML config, so the plugin's own hive.config.yaml (metrics on) would be
 * honoured if a hook fell back to it.
 *
 * Run: node --test tests/hive-hooks/non-hive-project.behavior.test.js
 */

'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const PLUGIN_ROOT = path.join(__dirname, '..', '..');
const MANIFEST = JSON.parse(fs.readFileSync(path.join(PLUGIN_ROOT, '.claude-plugin', 'plugin.json'), 'utf8'));

// Reads `.section.key` from a YAML file, two levels deep: enough for the keys
// the hooks ask for.
const YQ_STUB = `#!/usr/bin/env bash
expr="" file=""
for a in "$@"; do case "$a" in -*) ;; .*) expr="$a" ;; *) file="$a" ;; esac; done
section="\${expr#.}"; key="\${section#*.}"; section="\${section%%.*}"
awk -v s="$section" -v k="$key" '
  $0 ~ "^" s ":" { in_s=1; next }
  in_s && /^[^[:space:]#]/ { in_s=0 }
  in_s && $0 ~ "^[[:space:]]+" k ":" { sub("^[[:space:]]+" k ":[[:space:]]*", ""); sub(/[[:space:]]*#.*$/, ""); print; found=1; exit }
  END { if (!found) print "null" }
' "$file"
`;

function hookCommands() {
  const out = [];
  for (const [event, groups] of Object.entries(MANIFEST.hooks)) {
    for (const group of groups) {
      for (const hook of group.hooks) {
        // Only the plugin's hook scripts: the SessionStart ChromaDB launcher
        // writes outside the project by design and is started in the background.
        if (hook.command.includes('/hooks/')) out.push({ event, command: hook.command });
      }
    }
  }
  return out;
}

function sandbox(t) {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'hive-nonhive-')));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const home = path.join(root, 'home');
  const bin = path.join(root, 'bin');
  const repo = path.join(root, 'repo');
  for (const d of [home, bin, repo, path.join(repo, 'src')]) fs.mkdirSync(d);
  fs.writeFileSync(path.join(bin, 'yq'), YQ_STUB, { mode: 0o755 });
  const git = (...args) => spawnSync('git', args, { cwd: repo, encoding: 'utf8' });
  git('init', '-q');
  fs.writeFileSync(path.join(repo, 'src', 'a.txt'), 'a\n');
  git('add', '-A');
  git('-c', 'user.name=hive-test', '-c', 'user.email=hive-test@example.invalid', 'commit', '-qm', 'init');

  const transcript = path.join(root, 'session.jsonl');
  const lines = [
    { type: 'user', message: { content: '/plan something' } },
    { type: 'assistant', message: { model: 'm', usage: { input_tokens: 5, output_tokens: 7 }, content: [{ type: 'tool_use', name: 'Skill', input: { skill: 'plan' } }] } },
  ];
  fs.writeFileSync(transcript, `${lines.map((l) => JSON.stringify(l)).join('\n')}\n`);

  const env = { ...process.env, HOME: home, PATH: `${bin}:${process.env.PATH}`, CLAUDE_PLUGIN_ROOT: PLUGIN_ROOT };
  for (const k of ['HIVE_ROOT', 'HIVE_STATE_DIR', 'CONFIG_FILE', 'CONFIG', 'CLAUDE_PROJECT_DIR']) delete env[k];
  return { repo, transcript, env, git };
}

function runAll(s, cwd, extraEnv) {
  for (const { event, command } of hookCommands()) {
    const payload = {
      session_id: 'sess-1', transcript_path: s.transcript, cwd, hook_event_name: event,
      prompt: '/plan something', tool_name: event === 'PreToolUse' ? 'Skill' : undefined,
      tool_input: { skill: 'plan', subagent_type: 'developer', prompt: 'p' },
      agent_id: 'agent-1', agent_transcript_path: s.transcript,
    };
    const r = spawnSync('bash', ['-c', command], {
      input: JSON.stringify(payload), encoding: 'utf8', cwd, env: { ...s.env, ...extraEnv }, timeout: 20000,
    });
    assert.notEqual(r.error?.code, 'ETIMEDOUT', `${event}: ${command} timed out`);
  }
}

const untouched = (s) => assert.equal(s.git('status', '--porcelain', '--ignored').stdout, '');

test('no hive.config.yaml, CLAUDE_PROJECT_DIR set: git status is unchanged', (t) => {
  const s = sandbox(t);
  runAll(s, s.repo, { CLAUDE_PROJECT_DIR: s.repo });
  untouched(s);
});

test('no hive.config.yaml, no CLAUDE_PROJECT_DIR: the plugin\'s own config is not used', (t) => {
  const s = sandbox(t);
  runAll(s, s.repo, {});
  untouched(s);
});

test('no hive.config.yaml, session started in a subfolder: git status is unchanged', (t) => {
  const s = sandbox(t);
  const sub = path.join(s.repo, 'src');
  runAll(s, sub, { CLAUDE_PROJECT_DIR: sub });
  runAll(s, sub, {});
  untouched(s);
});

test('a Hive project with metrics on still gets its Stop metrics', (t) => {
  const s = sandbox(t);
  fs.writeFileSync(path.join(s.repo, 'hive.config.yaml'), 'paths:\n  state_dir: .pHive\nmetrics:\n  enabled: true\n');
  const r = spawnSync('bash', [path.join(PLUGIN_ROOT, 'hooks', 'metrics-stop-dispatch.sh')], {
    input: JSON.stringify({ session_id: 'sess-1', transcript_path: s.transcript }),
    encoding: 'utf8', cwd: s.repo, env: { ...s.env, CLAUDE_PROJECT_DIR: s.repo }, timeout: 20000,
  });
  assert.equal(r.status, 0, r.stderr);
  assert.ok(fs.existsSync(path.join(s.repo, '.pHive', 'metrics', 'events', 'stop-sess-1.jsonl')));
});
