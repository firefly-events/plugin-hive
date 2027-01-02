# Grill Record — link-expiry

**Source draft:** .pHive/epics/link-expiry/docs/design-discussion.md
**CONTEXT.md substrate:** present
**inconsistency_risk_signals:** present
**round_number:** 1
**unresolved_count:** 3
**Generated:** 2027-01-02T02:55:03Z

## Summary

- Vocabulary mismatches: 1 finding
- Hidden assumptions: 2 findings
- Unresolved tensions: clean
- Convention violations: clean
- Posture mismatches: clean

Claims were checked against `src/` and `test/` with throwaway probes on a copy of `src/` outside the repo (Node 24.18.1). Node 20 was not run.

## Vocabulary mismatches

- **V1** — The draft adds `expiresAt` to the stored record, but CONTEXT.md defines a Link as exactly `code`, `url`, `createdAt` and `hits`, and the draft's file list does not include the glossary.
  - Draft location: lines 29 and 33 ("records `expiresAt` in epoch milliseconds", "Stats gains `expiresAt`"); line 79 ("Files affected: 4")
  - Reference: `.pHive/CONTEXT.md`, Terminology, **Link** (and **Stats**, "the full link record")
  - Note: the glossary also has no term for an expired link, which the draft uses throughout. The team file gives no member write access to `.pHive/CONTEXT.md`.
  - Question for planner: does `link-ttl` update the Link definition (and add "expired") in CONTEXT.md, and who makes that edit?

## Hidden assumptions

- **H1** — The draft assumes the request-target parse is the only path that can throw in the handler. It is not: a stored URL with a character outside Latin-1 stops the server on its first redirect.
  - Draft location: line 45 ("I found no other path that throws. I would not add a catch-all"); also line 27 (the fix is scoped to line 31 only)
  - Evidence: `POST /links` with `{"url":"https://example.com/日本"}` answers 201. `GET /:code` then throws `ERR_INVALID_CHAR` ("Invalid character in header content [\"location\"]") at `res.writeHead` (`src/server.js:59`), inside the async handler, and the process exits 1 with no response. The same happens for `https://пример.рф/`, an emoji path, `https://exa\nmple.com/x` and a URL containing `\u0000`. `isHttpUrl` (`src/server.js:21`) accepts all of these because `new URL()` normalises them, but line 43 stores the raw string. `https://example.com/é` (Latin-1) redirects normally.
  - Why this matters: after `reject-malformed-targets` ships as drafted, two ordinary requests still stop the server, so the requirement's "fix the crash" is only met for the one trigger kickoff happened to find. It also falsifies the stated reason for not adding a catch-all, and the draft's own north star lists "validation stops at the URL scheme" as a pain point (line 5).
  - Confirmed as drafted: the target list on line 17 is right (all six targets exit with `ERR_INVALID_URL`, GET and POST alike; `//x`, `/%`, `*`, `//links/abc`, `/?ttl` answer 404).
  - Question for planner: is this second crash in scope for story 1, and if so does the design handle it at the source (what gets stored or validated at create), at the redirect, or with the handler-wide catch that line 45 rules out? Whichever is chosen, which test proves the server survives it?

- **H2** — The verification plan assumes "live at creation" plus "410 at the exact expiry moment" pins down the TTL arithmetic. It does not: an implementation that forgets to multiply `ttlSeconds` by 1000 passes every listed test.
  - Draft location: lines 67 to 70 ("live link with a TTL: 302 and 200; at the exact expiry moment: 410 on both routes")
  - Why this matters: with `expiresAt = Date.now() + ttlSeconds`, the link is live at creation and is already expired at `createdAt + ttlSeconds * 1000`, so both assertions hold while a 60-second link actually dies after 60 milliseconds. A test that takes the expiry moment from the stats body's `expiresAt` is weaker still, because it checks the field against itself. No listed case asserts that a link is still live late in its lifetime.
  - Confirmed as drafted: `t.mock.method(Date, 'now', ...)` does reach the store through real `fetch` requests on the shared server, forwards (to the end of the Date range) and backwards, and restores cleanly for the next test (line 23).
  - Question for planner: should the plan add a case one millisecond before `createdAt + ttlSeconds * 1000` (302 and 200), with the expected moment computed from the request's `ttlSeconds` rather than read back from `expiresAt`?

## Unresolved tensions

Clean. The two tensions the research brief signalled are both carried to the user rather than left implicit: "links live forever" as reachability versus storage is open question 4 (line 56) with the no-sweeper rationale on line 37, and the valid range of `ttlSeconds` is settled on line 31 with `null` raised as open question 2.

## Convention violations

Clean. Errors stay JSON `{error}`, there are no new dependencies, each proposed behaviour has a listed test (subject to H2), and the README update covers the documentation concern in `.pHive/cross-cutting-concerns.yaml` (subject to V1).

## Posture mismatches

Clean. Two small stories and a one-function helper fit "readable in five minutes". How H1 is resolved will test that posture, but the draft as written does not depart from it.

## Notes

- Not findings, checked and left alone: `1e400` does reach the handler as `Infinity` today and is ignored (line 42 is accurate). A TTL near `Number.MAX_SAFE_INTEGER` passes the proposed check and yields an `expiresAt` that is not a safe integer and is outside the Date range; it is still finite, serialises as a number and behaves as "never", so nothing breaks.
- `hit()` counting before return (`src/store.js:22`) and stats returning the record as is (`src/server.js:51`) are as the draft describes.
- The existing tests share one `createServer()` with no store handle (`test/server.test.js:9`), so the "expired redirect does not add a hit" test needs its own server and store, as line 41 says.

## Out of scope (this pass)

Grill does NOT propose solutions, score quality, gate work, or prioritize findings. Each finding ends with a question for the planner; the planner's job is to revise the draft (or document accepted deviations) before stories are written.
