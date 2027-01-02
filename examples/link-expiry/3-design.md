# Design discussion: link-expiry

Status: approved by the user, all recommendations accepted

**North star:** a shortener you can read in five minutes, for developers who want a small self-hosted one, with a handful of users. Pain points: links live forever, and validation stops at the URL scheme.

## 1. What Are We Doing?

Two changes. First, a link can be created with an optional `ttlSeconds`. Once that time has passed, the redirect and the stats route both answer 410. A link created without it never expires.

Second, a request such as `GET //` must get an error response instead of stopping the server.

Done means both behaviours are covered by tests, the README describes `ttlSeconds` and 410, and existing requests behave as before.

## 2. What I Found

The crash is wider than `GET //`. Line 31 of `src/server.js` passes the raw request target to `new URL()`, which throws on `//`, `///`, `//[`, `/\`, `//:0/x` and `http://[`. Any method triggers it. The fix belongs at that parse, not in a special case for `//`.

**There is a second way to stop the server.** `POST /links` accepts `https://example.com/日本`, and the first visit to that link exits the process with `ERR_INVALID_CHAR`. `isHttpUrl` checks the parsed URL, but line 59 writes the raw string into the `location` header, which cannot hold those characters. A URL containing a newline does the same. Both reviewers found this and I reproduced it.

Stats returns the stored record directly (`src/server.js:51`). If the record gains an expiry field, stats shows it without further work.

`hit()` adds to the count before it returns the link (`src/store.js:22`). CONTEXT.md defines a hit as one redirect served, and a 410 is not a redirect, so expiry has to be checked before the count changes.

Tests can move the clock by mocking `Date.now`. I confirmed this works through a real HTTP request, so there is no need for sleeps or an injected clock.

## 3. My Proposed Approach

**Crash first.** Wrap the parse at line 31 in a try/catch and answer 400 `{"error": "invalid request target"}`. It is a live fault, it stands alone, and it is the smaller change.

In the same story, send `new URL(link.url).href` as the `location`. That percent-encodes the characters a header cannot hold, so these links work instead of being refused. I tried it on a copy: both inputs then redirect with 302. The one visible change is that a bare `https://example.com` redirects to `https://example.com/`, which is the same address. The `url` in the POST and stats responses stays as the user typed it.

**Store.** `create(url, ttlSeconds)` records `expiresAt` in epoch milliseconds, or `null` when there is no TTL. A small `isExpired(link)` helper in `src/store.js` returns true when `expiresAt` is set and `Date.now() >= expiresAt`. `hit()` does not change.

**Server.** `POST /links` validates `ttlSeconds` when the key is present. The check comes after the URL check, which already turns away a `null` body. The value must be a positive safe integer; anything else, including `null`, `0`, `"60"` and `1.5`, answers 400 `{"error": "ttlSeconds must be a positive integer"}`. Both read routes answer 404 for an unknown code, then 410 `{"error": "link expired"}` for an expired one. The redirect route calls `get()`, decides 404 or 410, and only then calls `hit()`. That reads the clock once per request, so a link cannot be counted and refused in the same request.

**Response shape.** Stats gains `expiresAt`. The `POST /links` response stays `{code, url}`.

**Docs.** Add `ttlSeconds` and the 410 to the README endpoint list. Add `expiresAt` to the Link entry in `.pHive/CONTEXT.md`, plus an Expired term. No team member can write that file, so the orchestrator makes that edit.

I would not add a sweeper. Forgetting an expired link would turn its 410 into a 404, which breaks the requirement.

## 4. What Could Go Wrong

- **Medium: counting hits on expired links.** Covered by checking expiry before calling `hit()`. Stats on an expired link is 410, so the count is not visible over HTTP and the test has to read it from a store passed to `createServer`.
- **Medium: a bad TTL that looks permanent.** `1e400` parses to `Infinity`, which JSON writes as `null`, the same as "never expires". The safe-integer check rejects it.
- **Low: memory.** Expired links stay in the Map until restart, as every link does today. At a handful of users I accept this.
- **Low: clients that compare the whole stats body.** They will see a new `expiresAt` field.
- **High if left out: the redirect crash.** Fixing only `GET //` leaves the server stoppable with two ordinary requests. See question 1.
- **Low: other throws in the handler.** With both fixes in, neither reviewer nor I found another. I would not add a catch-all, which would hide the next one.

## 5. Dependencies and Constraints

No new dependencies. Node >=20 stays the floor, and `t.mock.method` is available there. Both stories edit `src/server.js` and the same test file, so they run one after the other. There is no CI, so `npm test` is the only gate.

## 6. Open Questions

All answered: the user accepted every recommendation below.

1. **Should the redirect crash be fixed in this epic too?** You asked only for `GET //`. I recommend yes: it is the same kind of fault and a one-line fix.
2. **Should a bad request target answer 400 or 404?** I recommend 400, because the target cannot be parsed at all.
3. **Should `ttlSeconds: null` mean "never expires" or be rejected?** I recommend rejecting it, so only leaving the key out means never.
4. **Should the `POST /links` response include `expiresAt`?** I recommend leaving it out, because stats already shows it.
5. **Is it fine for expired links to stay in memory until restart?** I recommend yes, since a 410 depends on remembering them.

## 7. Verification Strategy

```
VERIFICATION PLAN:
  Tools: node:test through npm test
  Platforms: Node 24 locally; Node 20 is the declared floor but is not run here
  Automated:
    - each crashing target gets 400, and the same server then answers a normal request
      (raw node:http or node:net requests with a timeout, because fetch rewrites some targets)
    - a link to https://example.com/日本 redirects with 302 and the server stays up
    - with ttlSeconds 60: 302 and 200 at createdAt + 59,999 ms, 410 on both routes at + 60,000 ms
      (this also catches a missing seconds-to-milliseconds conversion)
    - link without a TTL: still 302 far in the future
    - invalid ttlSeconds values: 400
    - an expired redirect does not add a hit (needs its own createServer(store))
  Manual: none
  Not verifying: load or memory growth, out of proportion for this project
```

## 8. Scale Assessment

```
SCALE ASSESSMENT:
  Files affected: 5 (src/server.js, src/store.js, test/server.test.js, README.md, .pHive/CONTEXT.md)
  Subsystems: HTTP handler, in-memory store
  Migration required: no
  Cross-team coordination: no
  Unknowns: 5, all small behaviour choices

  RECOMMENDATION: Proceed to stories
  RATIONALE: Small. One service, two source files, no data to migrate.
```

Likely stories, in order:

1. `survive-bad-input`: answer 400 to a bad target, and encode the redirect location.
2. `link-ttl`: `ttlSeconds`, 410 on both routes, README.

SCOPE_CLASS: single-epic

<figure data-placeholder="concept illustration — image generation unavailable">
</figure>
