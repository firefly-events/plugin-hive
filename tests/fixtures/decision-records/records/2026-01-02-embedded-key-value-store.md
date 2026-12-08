---
id: 2026-01-02-embedded-key-value-store
status: accepted
date: "2026-01-02"
ticket: null
prs: []
supersedes: []
repo: example-org/example-repo
---

# Use an embedded key-value store for local state

## Context and Problem Statement

Synthetic fixture for the plugin-hive decision-record tests: a historical record with no
ticket, so its id is a date slug.

## Considered Options

- Embedded key-value store
- Networked database server

## Decision Outcome

Use the embedded store. The example runs on one host, where a separate server adds work
without meeting a requirement.

### Confirmation

The example starts with no database process running.
