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

Every implement step that ran must have changed a file or made a commit. If one did not, the gate
fails, whatever its report says. Two exceptions:

- **One step had nothing to do.** The agent adds `nothing_to_do: <reason>` to its report. That is
  accepted when another implement step did change something.
- **The whole story changes nothing Git can show.** Put `no_change_expected: <reason>` in the story
  file before the run. Only the story can say this; an agent cannot.

The reason is logged and returned by the gate as `no_change_reasons`. `true` or an empty text is not a reason.

What the check does not see: files Git ignores, Hive's own state (`.pHive/`), commits in another
worktree or branch, edits in a submodule that was already dirty, and files in an untracked nested
repository. It proves that something changed, not that it is right: a junk file or an empty commit counts.

One local run at a time may implement in a checkout, because two agents there would each be credited
with the other's work. A second run is refused; give it its own Git worktree. Other tools, or you,
editing files during the step still count as a change.

With Multica the input is absent, because reconcile already fetches and merges the agent's commit.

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
