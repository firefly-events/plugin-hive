# Completion Contract (tmux / `Agent(name:)` dispatch)

Canonical source for the `SubagentStop` completion-marker instruction.
`hooks/notify-agent-complete.sh` is the only hook bound to `SubagentStop`, and
it derives its verdict solely from the agent's own transcript: the last
`write-task-status.sh` command, if it ran on its own, without error, and as the
agent's last tool call (no exit-status field exists in the payload; exact rules in
`hive/lib/agent_verdict.py`). Every prompt-assembly path that dispatches work over the
`Agent(name:)` tmux backend — whether a solo spawn or a named-teammate spawn
inside a team description — MUST append this block, verbatim, as part of the
assembled prompt, or the dispatched agent has no way to record a verdict and
`notify-agent-complete.sh` records `unknown`.
Every reader must treat `unknown` as "not done": check the evidence or ask,
and never merge, advance or close on it.

**Consumers (keep byte-identical to the block below — drift between copies
silently reintroduces the wr-5 signal-poisoning gap in whichever copy falls
out of sync):**
- `skills/hive/skills/agent-spawn/SKILL.md` §7.2 (solo `Agent(name:)` spawn)
- `skills/execute/references/team-execution.md` (team-execution per-story
  teammate prompt template)

Not required on the cmux path (no `SubagentStop` binding; completion is
detected via the `[STORY-COMPLETE:{story-id}]` scrollback marker instead) or
for Bash `run_in_background` dispatch (no completion hook exists for that
path at all — carve-out, not fixed).

```
## Completion Contract
Before you finish, after you have read the results of your checks, run exactly
one of these as your LAST action, as a separate command with nothing else in it:
  bash "${HIVE_PLUGIN_ROOT}/hooks/write-task-status.sh" success
  bash "${HIVE_PLUGIN_ROOT}/hooks/write-task-status.sh" failure
Use "success" only if every acceptance criterion for this task was met and
all required tests pass. Use "failure" otherwise. Do not chain it to another
command (no &&, ||, ; or if) and do not send it together with other tool calls:
such a report is not counted. Write your records and send your messages first:
any tool call after the report cancels it. If you are given more work
afterwards, report again when that is done. If you skip this step the result is
recorded as unknown, and the story is not counted as done even if your work was
correct.
```

`HIVE_PLUGIN_ROOT` comes from `hooks/session-env.sh`, which runs when a session
starts in a Hive project. If it is empty in your shell (for example because
kickoff ran in this same session), write the plugin's full path in the block
instead, or the agent cannot report.
