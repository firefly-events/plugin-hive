/**
 * SQLite driver loader for the Node session/KG bridge (PANT-1651).
 *
 * Prefers `better-sqlite3`. Its native addon is built for one Node ABI, so an
 * install made under Node 24 fails to load under Node 22 (ERR_DLOPEN_FAILED,
 * "compiled against a different Node.js version"), and KG writes silently
 * stopped. When it can't be loaded, fall back to Node's built-in `node:sqlite`
 * (Node >= 22.5), wrapped to the subset of the better-sqlite3 API the bridge
 * uses: `new Database(path, { readonly, fileMustExist })` (or call without
 * `new`), `prepare(sql).run/get/all`, `exec`, `pragma`, `transaction`,
 * `close`.
 *
 * HIVE_SQLITE_DRIVER=better-sqlite3|node forces one driver (tests, triage).
 *
 * CommonJS so both the CJS scripts and the ESM session stack (createRequire)
 * can load it. Lives under the session-* bridge surface (CLAUDE.md).
 */

'use strict';

const fs = require('node:fs');

function loadBetterSqlite3() {
  // eslint-disable-next-line global-require
  return require('better-sqlite3');
}

function loadNodeSqlite() {
  // node:sqlite prints an ExperimentalWarning on Node 22; it is not an error.
  // eslint-disable-next-line global-require
  const { DatabaseSync } = require('node:sqlite');

  function NodeSqliteDatabase(filename, options = {}) {
    if (!(this instanceof NodeSqliteDatabase)) {
      return new NodeSqliteDatabase(filename, options);
    }
    if (options.fileMustExist && filename !== ':memory:' && !fs.existsSync(filename)) {
      const err = new Error(`unable to open database file: ${filename}`);
      err.code = 'SQLITE_CANTOPEN';
      throw err;
    }
    this.name = filename;
    this.readonly = Boolean(options.readonly);
    this.open = true;
    this._db = new DatabaseSync(filename, { readOnly: this.readonly });
    this._txDepth = 0;
  }

  NodeSqliteDatabase.prototype.prepare = function prepare(sql) {
    return this._db.prepare(sql);
  };

  NodeSqliteDatabase.prototype.exec = function exec(sql) {
    this._db.exec(sql);
    return this;
  };

  NodeSqliteDatabase.prototype.pragma = function pragma(source, options = {}) {
    const rows = this._db.prepare(`PRAGMA ${source}`).all();
    if (options.simple) {
      const first = rows[0];
      return first === undefined ? undefined : Object.values(first)[0];
    }
    return rows;
  };

  // better-sqlite3 semantics: BEGIN/COMMIT, ROLLBACK on throw; nested calls
  // become savepoints.
  NodeSqliteDatabase.prototype.transaction = function transaction(fn) {
    const self = this;
    return function runInTransaction(...args) {
      const depth = self._txDepth;
      const savepoint = `hive_sp_${depth}`;
      self._db.exec(depth === 0 ? 'BEGIN' : `SAVEPOINT ${savepoint}`);
      self._txDepth += 1;
      try {
        const result = fn.apply(this, args);
        self._txDepth -= 1;
        self._db.exec(depth === 0 ? 'COMMIT' : `RELEASE ${savepoint}`);
        return result;
      } catch (err) {
        self._txDepth -= 1;
        try {
          self._db.exec(depth === 0 ? 'ROLLBACK' : `ROLLBACK TO ${savepoint}; RELEASE ${savepoint}`);
        } catch {
          // The failed statement may already have ended the transaction.
        }
        throw err;
      }
    };
  };

  NodeSqliteDatabase.prototype.close = function close() {
    if (this.open) {
      this._db.close();
      this.open = false;
    }
    return this;
  };

  NodeSqliteDatabase.driver = 'node:sqlite';
  return NodeSqliteDatabase;
}

/**
 * Return a better-sqlite3-compatible Database constructor.
 * Throws only when neither driver is available.
 */
function loadSqlite(env = process.env) {
  const forced = (env.HIVE_SQLITE_DRIVER || '').trim();
  if (forced === 'node') return loadNodeSqlite();
  if (forced === 'better-sqlite3') return loadBetterSqlite3();

  let nativeErr;
  try {
    return loadBetterSqlite3();
  } catch (err) {
    nativeErr = err;
  }
  try {
    return loadNodeSqlite();
  } catch (fallbackErr) {
    const err = new Error(
      `better-sqlite3 not available (${nativeErr && nativeErr.message}) and node:sqlite `
      + `not available (${fallbackErr.message})`,
    );
    err.cause = nativeErr;
    throw err;
  }
}

module.exports = { loadSqlite };
