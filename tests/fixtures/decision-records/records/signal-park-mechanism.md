---
id: PANT-1252
status: accepted
date: "2026-10-31"
ticket: PANT-1252
prs:
  - https://github.com/mdostal/pantheon-v2/pull/523
supersedes: []
repo: mdostal/pantheon-v2
epic: minerva-agnostic-async-lifecycle
---

# Resume signal parks with a push and expire them through the existing waker

## Context and Problem Statement

**Story:** p3-02-signal-park (PANT-1252), epic minerva-agnostic-async-lifecycle

This is the research step the story requires before any code. Each claim names the code it was
checked against, in this repo at `dev` (`1c86ed5`, which includes PANT-1251).

## Considered Options

- Reuse the surface-events route.
- Ask the host to poll for a signal using a probe.
- Use a dedicated push route and the existing waker.

## Decision Outcome

| Concern | Choice |
|---|---|
| Park | `POST /api/parks/signal` `{issue_id, record}`: `reason.kind: "awaiting-signal"`, `not_after` **required** and in the future. Writes `metadata.park_record`, then native `backlog` with `suppress_run`. Same 409s as the time park (unassigned, or already has a `blocked_reason`) |
| Signal | `POST /api/parks/signal/:issue/signal` `{signal_key, run_id, park_epoch, source, observed_at?, detail?}`, sent by the integration's own adapter, on its own device, with its own credential |
| Resume | write `metadata.park_resumed` (the claim: `park_key`, `signal_key`, `source`, `at`), then `PUT {"status":"todo","suppress_run":true}`. Auriga's assigned-idle pass reruns the ticket, exactly as after a time-park wake |
| Exactly once | a second signal for the same `(run_id, park_epoch)` finds `park_resumed.park_key` equal and the ticket out of `backlog`: `200 already_resumed`, no write. Two signals racing in core-api are serialised per ticket in-process |
| Wrong key | `422 refused`, nothing written |
| Old epoch / not parked | `409 stale_handle`; the signal is recorded in `metadata.park_signal_stale`, never applied |
| Expiry | the waker (and `GET /api/blockers` directly) as above. Never a deletion: the record stays |
| A park with no `not_after` | the route refuses it (400). One written by hand is treated as already expired and surfaced, so a signal park can never wait silently |

The run resumed through a ticket wake is `resumed` from the host's point of view. Whether the
integration then reattaches its session or rebuilds from `state_ref` is its own `resume()` call
(the contract's mandatory degraded path), which the host does not see, so the route reports no
`resumed_via`.

### Why the waker, and is that polling?

The operator's rule is no repeated polling by anyone. The withdrawn `ProbeSpec.interval_seconds`
was polling: the host asking the outside world, on a timer, whether the thing had happened. The
signal park does not ask anyone anything. The integration pushes once.

The only clock involved is the park waker that PANT-1251 already declared (`PARK_WAKER_ENABLED`,
`PARK_WAKER_INTERVAL_MS`, `GET /api/runners/park-waker`). It reads the board it already reads and
compares `not_after` with now. No new timer, no new interval, no new knob. With the waker off,
`GET /api/blockers` still lists an expired signal park, because it computes the expiry itself.

## Integrations that cannot push

They park with `awaiting-time` instead, and re-check when woken: the round trip plugin-hive's
`renew_envelope()` + `deadline_expired_action: re-emit` already implements. The re-check runs in
the integration's own run, on its own device. The host still runs nothing.

### Consequences

- One core-api process. The in-process per-ticket lock does not span two core-api replicas; two
  replicas racing would both write the same `park_resumed` and the same suppressed `todo`, which
  is still one resume (Auriga reruns a `todo` ticket once), but both would answer `resumed`.
- The routes have no auth of their own, like every `/api/feed` and `/api/parks` route: core-api is
  reached on the internal network or through the authenticated edge.
- A signal that arrives after expiry gets `stale_handle` (the ticket is `blocked`, not `backlog`)
  and is recorded in `park_signal_stale`. The operator decides: clear the reason and set `todo`, or
  close the ticket.
- The waker scans the default Multica workspace only, as for time parks.

### Confirmation

Check the [parks API tests](../../core/api/parks.test.ts) and [park waker tests](../../core/runners/park-waker.test.ts) for signaling and expiry.

## More Information

### Research findings

**The surface-events route cannot be reused as-is.** `POST /api/feed/questions/:ticket/surface-events`
(`core/api/feed.ts`, `recordSurfaceEvent`) reads the ticket and answers 409 `"is not a question
ticket"` when `isQuestion(issue)` is false. A parked work ticket is not a question ticket. Widening
that route would put a second, unrelated meaning (a run's wake-up) behind a question-surface URL and
behind `answer_claimed_by`. The signal park gets its **own route** under `/api/parks`, next to
`POST /api/parks/time`. What it copies from surface-events is the shape: one POST from the
integration, validated with `validateBody`, idempotent, and a claim so two writers do not
interleave.

**No executor pattern is being copied.** The park code (`core/api/parks.ts`,
`core/runners/park-waker.ts`, `contracts/l1/interaction-lifecycle.ts`) imports nothing that can run
a process. Every `core/` file that imports `node:child_process` runs a fixed binary (`multica`,
`docker`, `git`, `df`) with arguments built in code. Two of them read `metadata`:
`dispatch-metrics.ts` (Stimula counters, for display) and `substrate.ts` (the runtime's own
`metadata.cli_version`, not a ticket's). Neither passes a metadata value to an exec call.
`AwaitingSignalReasonSchema` has `signal_key` and an optional `not_after`, and nothing else: zod
strips a `command` or `interval_seconds` field before the record is stored.

**How `not_after` reaches the operator.** `core/api/blockers.ts` lists an assigned native-`backlog`
ticket under no kind (the table in `time-park-mechanism.md` holds for a signal park too). So an
expired signal park would be invisible unless something surfaces it. Two things now do, and either
one is enough:

1. The park waker, on its existing tick, moves an expired signal park to native `blocked` with a
   `needs-operator: signal park expired waiting for signal "<key>" ...` reason, with `suppress_run`.
   `GET /api/blockers` then lists it as `needs_operator_ticket`, and the ask names the signal.
2. `buildBlockersReport` lists an expired signal park still sitting in `backlog` (the waker is off,
   or has not ticked yet) as `needs_operator_ticket` itself, with the same ask. Once the waker has
   moved it to `blocked`, it is no longer in `backlog`, so it is listed once, not twice.
