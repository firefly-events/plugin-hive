import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');

function repoPath(...parts) {
  return path.join(repoRoot, ...parts);
}

async function readText(...parts) {
  return readFile(repoPath(...parts), 'utf8');
}

async function readJson(...parts) {
  return JSON.parse(await readText(...parts));
}

function readmeBadgeLine(readme) {
  return readme
    .split('\n')
    .find((line) => line.includes('img.shields.io/badge/version-'));
}

// The multica execute mode shipped in 2.7.0. Later releases bump the version,
// so assert that the release manifests and README badge agree with
// plugin.json, and that the 2.7.0 CHANGELOG entry still documents the mode.
test('multica execute mode docs and release versions are aligned', async () => {
  const [
    pluginJson,
    marketplaceJson,
    readme,
    changelog,
    guide,
  ] = await Promise.all([
    readJson('.claude-plugin', 'plugin.json'),
    readJson('.claude-plugin', 'marketplace.json'),
    readText('README.md'),
    readText('CHANGELOG.md'),
    readText('GUIDE.md'),
  ]);

  const version = pluginJson.version;
  assert.match(version, /^\d+\.\d+\.\d+$/);
  assert.equal(marketplaceJson.version, version);
  assert.equal(marketplaceJson.plugins[0].version, version);

  assert.ok(
    readmeBadgeLine(readme).includes(`version-${version}-green`),
    `README.md version badge shows ${version}`,
  );

  assert.match(changelog, /^## \[2\.7\.0\]/m);
  for (const needle of [
    'multica',
    'execute-mode-multica',
    'HIVE_EXECUTION_MODE',
    '/hive:multica-init',
  ]) {
    assert.ok(changelog.includes(needle), `CHANGELOG.md contains ${needle}`);
  }

  for (const needle of [
    'HIVE_EXECUTION_MODE=multica',
    // README shows the knob as a YAML block (execution:\n  mode: multica).
    'execution.mode',
    'mode: multica',
  ]) {
    assert.ok(readme.includes(needle), `README.md contains ${needle}`);
  }

  for (const needle of [
    'whole-story',
    'fail-loud',
    'multica-run.yaml',
  ]) {
    assert.ok(guide.includes(needle), `GUIDE.md contains ${needle}`);
  }
});
