---
id: EXMPL-12
status: accepted
date: "2026-01-15"
ticket: EXMPL-12
prs:
  - https://github.com/example-org/example-repo/pull/34
supersedes: []
repo: example-org/example-repo
epic: example-job-queue
---

# Resume parked jobs with a push instead of a poll

## Context and Problem Statement

Synthetic fixture for the plugin-hive decision-record tests. A worker parks a job while it
waits for an external event. The example service must decide how a parked job learns that
the event arrived.

## Considered Options

- Poll the event store on a timer.
- Push a resume message when the event arrives.

## Decision Outcome

Chosen option: "Push a resume message when the event arrives", because it wakes the job
without a timer per parked job.

### Confirmation

A test parks a job, sends the event, and asserts the job resumes without a poll.

## Evidence

- Timer cost measured in the example: example/worker.py:10
