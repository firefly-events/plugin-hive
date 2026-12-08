// PANT-1651 item 4: the KG bridge must work on Node 22 even when the
// better-sqlite3 native addon can't load. session-sqlite.cjs falls back to
// node:sqlite behind the better-sqlite3 API subset the bridge uses.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const { loadSqlite } = require(path.join(ROOT, 'hive/lib/session-sqlite.cjs'));

function tmpDb() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'hive-sqlite-'));
  return { dir, file: path.join(dir, 'kg.sqlite') };
}

test('node:sqlite fallback covers the better-sqlite3 subset the bridge uses', (t) => {
  const Database = loadSqlite({ HIVE_SQLITE_DRIVER: 'node' });
  assert.equal(Database.driver, 'node:sqlite');
  const { dir, file } = tmpDb();
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  const db = Database(file); // callable without `new`, like better-sqlite3
  db.pragma('foreign_keys = ON');
  assert.equal(db.pragma('foreign_keys', { simple: true }), 1);
  db.exec(`
    CREATE TABLE predicates (predicate TEXT PRIMARY KEY);
    CREATE TABLE triples (s TEXT, p TEXT REFERENCES predicates(predicate), o TEXT);
  `);
  db.prepare('INSERT INTO predicates VALUES (?)').run('uses');

  const insert = db.prepare('INSERT INTO triples VALUES (?, ?, ?)');
  const insertMany = db.transaction((rows) => {
    let n = 0;
    for (const r of rows) n += insert.run(...r).changes;
    return n;
  });
  assert.equal(insertMany([['a', 'uses', 'b'], ['c', 'uses', 'd']]), 2);

  // Throwing inside the transaction rolls the whole batch back.
  assert.throws(() => insertMany([['e', 'uses', 'f'], ['g', 'undeclared', 'h']]));
  assert.equal(db.prepare('SELECT COUNT(*) AS n FROM triples').get().n, 2);

  // Nested transactions become savepoints.
  const outer = db.transaction(() => {
    insert.run('x', 'uses', 'y');
    assert.throws(() => db.transaction(() => {
      insert.run('z', 'uses', 'w');
      throw new Error('inner');
    })());
  });
  outer();
  assert.deepEqual(
    db.prepare('SELECT s FROM triples ORDER BY s').all().map((r) => r.s),
    ['a', 'c', 'x'],
  );
  db.close();
  assert.equal(db.open, false);
});

test('fileMustExist and readonly behave like better-sqlite3', (t) => {
  const Database = loadSqlite({ HIVE_SQLITE_DRIVER: 'node' });
  const { dir, file } = tmpDb();
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));

  assert.throws(() => new Database(file, { fileMustExist: true }), /unable to open/);
  assert.equal(fs.existsSync(file), false);

  new Database(file).exec('CREATE TABLE t (x)').close();
  const ro = new Database(file, { readonly: true, fileMustExist: true });
  assert.throws(() => ro.exec('INSERT INTO t VALUES (1)'));
  ro.close();
});

test('auto mode returns a working driver whichever one loads', (t) => {
  const Database = loadSqlite({});
  const { dir, file } = tmpDb();
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const db = new Database(file);
  db.exec('CREATE TABLE t (x)');
  db.prepare('INSERT INTO t VALUES (?)').run(7);
  assert.equal(db.prepare('SELECT x FROM t').get().x, 7);
  db.close();
});
