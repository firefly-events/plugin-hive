# Running Hive's agents on Multica

Optional. By default Hive runs inside your Claude Code session and uses Claude Code's own subagents. You need none of this.

With [Multica](https://github.com/multica-ai/multica), each agent's work becomes a task that a separate worker runs. Hive keeps control of the order.

## What the checks do

Hive has a graph runner that follows a workflow file step by step. It is off by default.

- Before the check on a Multica step, Hive fetches the commit the agent made and merges it. That shows a commit exists.
- `/plan`'s check looks for its files on disk. They don't have to be committed.
- `/execute`'s code check only looks at what the agent reported. It doesn't read your files. Run your own tests before you merge.

## Turn it on

```yaml
# hive.config.yaml
planning:
  mode: multica
execution:
  mode: multica
```

For one run, set `HIVE_EXECUTE_MODE=multica` before you start Claude Code. The graph runner reads a different name, `HIVE_EXECUTION_MODE`.

## Before you start

1. Start the worker: `multica daemon start`.
2. `~/.multica/config.json` needs `server_url`, `token` and `workspace_id`. You can also set `MULTICA_SERVER_URL`, `MULTICA_TOKEN` and `MULTICA_WORKSPACE_ID`.
3. Run `/plugin-hive:multica-init` once per project. It links the project's Git address to the workspace. Without it, agents have nowhere to commit.
4. Claude agents can't sign in when the machine has no open desktop session. Send those steps to Codex agents with `agent_backends` in `hive.config.yaml`.

Hive's Multica tools don't start outside this repo yet ([#344](https://github.com/firefly-events/plugin-hive/issues/344)).

More: [Operations Guide](https://github.com/firefly-events/plugin-hive/blob/develop/docs/operations-guide.md#dag-on-multica-substrate) · [which mode does what](../hive/references/dispatch-parity.md)
