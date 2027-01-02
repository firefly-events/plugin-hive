# Running Hive's agents on Multica

Optional. By default Hive runs inside your Claude Code session and uses Claude Code's own subagents. You need none of this.

With [Multica](https://github.com/multica-ai/multica), each agent's work becomes a task that a separate worker runs. Hive keeps control of the order.

## What the checks do

Hive has a graph runner that follows a workflow file step by step. It is off by default.

- Before the check on a Multica step, Hive fetches the commit the agent made and merges it. That shows a commit exists.
- `/plan`'s check looks for its files on disk. They don't have to be committed.
- `/execute`'s code check only looks at what the agent reported. It doesn't read your files. Run your own tests before you merge.

## Turn it on

For one run, set both of these before you start Claude Code. Two parts of Hive read different names ([#363](https://github.com/firefly-events/plugin-hive/issues/363)):

```bash
export HIVE_EXECUTE_MODE=multica HIVE_EXECUTION_MODE=multica
```

To keep it on, put this in `hive.config.yaml`, and the `execution` part in `.pHive/hive.config.yaml` too:

```yaml
planning:
  mode: multica
execution:
  mode: multica
```

We read this from the code and checked which mode it picks. We didn't run Multica itself for this page.

## Before you start

1. Start the worker: `multica daemon start`.
2. `~/.multica/config.json` needs `server_url`, `token` and `workspace_id`. You can also set `MULTICA_SERVER_URL`, `MULTICA_TOKEN` and `MULTICA_WORKSPACE_ID`.
3. Run `/plugin-hive:multica-init` once per project. It links the project's Git address to the workspace. Without it, agents have nowhere to commit.
4. Claude agents can't sign in when the machine has no open desktop session. Send those steps to Codex agents with `agent_backends` in `hive.config.yaml`.

Hive's Multica tools need Node.js on your `PATH`. Until step 2 is done, the `hermes-multica` server connects but lists no tools.

More: [which mode does what](../hive/references/dispatch-parity.md)
