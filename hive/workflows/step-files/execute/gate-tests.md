# Gate: Tests Validation

## Purpose

Confirm that the implementation artifact is non-empty before the reviewer runs.
In TDD mode this guards that the developer's implementation (which must pass
the pre-written failing tests) actually exists in the tree.

## Predicate

```
implementation must not be empty
```

In local mode the gate also needs proof from Git that the code was written. The runner compares the
repository before and after the implement step and records the answer as `tree_changed`.
If the step changed no file and made no commit, the gate fails, whatever the report says.
Hive's own state files do not count. With Multica the input is absent, because
reconcile already fetches and merges the agent's commit.

## Retry policy

On gate failure, the upstream `implement` node re-runs up to `retry.max_attempts`
times (default 3). After the retry bound is exhausted the run fails — no infinite
loop, no LOOP primitive.

## Inputs

| Name             | Source      | Required | Notes                             |
|------------------|-------------|----------|-----------------------------------|
| `implementation` | step_output | required | Ref from the `implement` node.    |
| `tree_changed` | step_output | optional | Set in local mode only. |

## Outputs

| Name          | Type | Notes                       |
|---------------|------|-----------------------------|
| `gate_passed` | json | `true` when predicate holds. |
