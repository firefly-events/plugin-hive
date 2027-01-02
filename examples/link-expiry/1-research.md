# Research brief: link-expiry

## Summary

linkshort is two source files (95 lines) and five HTTP tests, all passing on Node 24. Expiry touches link creation, both read routes and the stored record. The `GET //` crash is one case of a wider fault: any request target that `new URL()` rejects ends the process.

## Key files and surfaces

- `src/server.js`: `createServer` (line 29) parses the target at line 31, then matches `POST /links` (33), `GET /links/:code` (47) and `GET /:code` (55).
- `src/store.js`: `LinkStore` with `create(url)` (6), `get(code)` (16) and `hit(code)` (20).
- `test/server.test.js`: one shared server on a random port, driven with `fetch`.
- `README.md`: lists the three endpoints.

## Patterns and conventions

- Errors are JSON `{error}` sent through `sendJson` (`src/server.js:7`).
- Stats returns the stored record as is (`src/server.js:51`), so a field added to the record appears in stats.
- Times are epoch milliseconds (`createdAt`, `src/store.js:11`).
- `.pHive/CONTEXT.md`: no runtime dependencies, every behaviour has a test, readable in five minutes. A hit is one redirect served.

## Constraints

- `package.json` allows Node >=20.
- The store is an in-process Map. Restarting loses every link.
- No libraries are involved, so there was nothing to validate in context7 (which is also not configured here).

## Evidence: the crash

Each target was sent over a raw socket to a fresh server, with GET and with POST. The method made no difference.

| Target | Result |
|---|---|
| `//`, `///`, `//[`, `/\`, `//:0/x`, `http://[` | no response, process exits 1 with `ERR_INVALID_URL` |
| `//x`, `/%`, `/a//`, `*`, `//links/abc`, `/?ttl` | 404, server stays up |

The handler is async, so the throw at line 31 becomes an unhandled rejection, which Node treats as fatal.

## Evidence: time and large numbers

- `t.mock.method(Date, 'now', ...)` in a test reaches the store through a real HTTP request. Tests can move the clock with no production change.
- `JSON.parse('1e400')` is `Infinity`, and `JSON.stringify` writes `Infinity` as `null`. `Number.isSafeInteger` rejects it.

## Risks

- Medium: `hit()` increments before returning (`src/store.js:22`), so an expiry check placed after it would count hits on expired links.
- Low: links are never removed from the Map today, and expiry alone does not change that.

## Open questions

See section 6 of `design-discussion.md`.

## INCONSISTENCY_RISK_SIGNALS

- Signal: hidden assumption | Where: user requirement | Detail: 410 requires remembering expired links, so expiry frees no memory.
- Signal: unresolved tension | Where: `.pHive/project-profile.yaml` | Detail: the pain point "links live forever" could mean either reachability or storage.
- Signal: hidden assumption | Where: user requirement | Detail: valid values for `ttlSeconds` are not stated.
