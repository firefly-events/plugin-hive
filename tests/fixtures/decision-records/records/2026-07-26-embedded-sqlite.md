---
id: 2026-07-26-embedded-sqlite
status: accepted
date: "2026-07-26"
ticket: null
prs: []
supersedes: []
repo: mdostal/pantheon-v2
---

# Use embedded SQLite for single-host bookkeeping

## Context and Problem Statement

Pantheon needs local bookkeeping. The [prior attempts](../intro/prior-attempts.md) documents the operational cost of managing extra daemons.

## Considered Options

- Embedded SQLite
- Postgres or another networked database server

## Decision Outcome

Use embedded SQLite. The plan scoped bookkeeping to a single host, where a separate database server adds operational work without meeting an identified requirement.

### Confirmation

Review the persistence design for embedded storage and verify that the planned bookkeeping path requires no separately managed database process. See the [original architecture analysis](../../.pHive/planning/architecture.md#decisions--alternatives-considered).

## More Information

This historical decision was first documented in the [original architecture analysis](../../.pHive/planning/architecture.md#decisions--alternatives-considered) on 2026-07-26.
