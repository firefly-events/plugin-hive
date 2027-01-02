# Hive — Maintainer Guide

## North Star

Hive is a composable preset for running an agentic SDLC inside Claude Code.
It packages teams, skills, workflows, review gates, memory, and task-tracking
adapters into a preset a maintainer can install into any project.

The substrate is deliberately separate from the preset. Plugin-hive defines
the operating system for planning, execution, and review; Multica provides the
user-directed substrate that runs implementation work without moving human
judgment out of the loop.

That reframe matters for maintenance:

- Hive stays composable. Skills and workflows remain small enough to replace,
  route around, or extend without rewriting the whole system.
- The user stays in charge. Human gates decide when plans are ready and when
  reviewed work is acceptable.
- Multica carries the execution substrate role. It owns the operational path
  for running implementation tasks while Hive keeps the workflow contract.

## Execution Model

The multica-substrate-adoption epic added an optional execution path without
changing the planning and review posture.

`/plugin-hive:plan` still runs interactively on the user's laptop. The planning team
reads the project, produces the design discussion and slice plan, and emits
agent-ready stories. The user remains present for the post-plan gate and can
approve, redirect, or ask for a rewrite before implementation starts.

`/plugin-hive:review` also remains interactive on the user's laptop. Review is still
the place where correctness, security, conventions, and domain fit are judged
before work is considered done. The post-review gate is preserved so the user
can accept the result, request fixes, or stop the run.

`/plugin-hive:execute` runs in your Claude Code session with Claude Code's own
subagents. You can have [Multica](docs/multica.md) run the agents instead.

The practical model is:

- `/plugin-hive:plan` produces stories and waits at the post-plan human gate.
- `/plugin-hive:execute` builds the approved stories.
- `/plugin-hive:review` evaluates the result and waits at the post-review human gate.
- Task state stays attached to the issue or story that caused the run.

### If you use Multica

Multica uses a per-task workdir model. Each task gets an isolated working
directory so implementation context, generated files, logs, and recovery state
do not collide with adjacent tasks. Maintainers should treat that workdir as
the task's operational envelope rather than a shared global workspace.

Session resumption is part of the same model. A task can resume from its saved
session state instead of forcing the maintainer to reconstruct context from
scratch. That makes interruptions, rate limits, and staged review loops
recoverable without changing the story contract.

For repository state, Multica uses per-(agent, issue) clones. The clone key is
the pair of the executing agent and the issue or story it is serving. This
keeps parallel work from crossing streams and gives each agent a stable place
to continue its own task. When reviewing dispatch or clone behavior, start from
that pair rather than assuming a single shared checkout.

The two human gates are load-bearing:

- post-plan: approves the plan and story set before implementation starts.
- post-review: approves or redirects reviewed implementation work.

The migration moment for this model is the multica-substrate-adoption epic.
Earlier releases framed Sandcastle and GitHub Actions as the primary autonomous
execution path. Since 2.7.0, Multica is the supported way to
run agents outside your session. It is still optional and off by default.
This repo's own config turns it on.

### Multica execute mode (v1)

v2.7.0 wires `/execute` to dispatch through Multica when `execution.mode: multica`. The v1 contract is whole-story-to-one-agent: the assigned developer runs the full classic workflow inside its own Multica work_dir, and Hive writes one `multica-run.yaml` episode marker per story (not per Hive workflow phase). Sidecar reviewer routing and per-phase markers are deferred to v2.

Polling, not SSE — `pollTaskUntilTerminal` checks `/active-task` and `/task-runs` every 5s by default (configurable via `execution.multica.poll_interval_seconds`). Wall-clock timeout per story defaults to 30 min and actively cancels the Multica task on expiry. Last 200 task messages are captured into `multica-run.messages.jsonl` sidecar for audit.

Bootstrap is mandatory before first run: `/plugin-hive:multica-init` reconciles `.pHive/multica/agents.yaml` against the workspace. The dispatch mode fails loud (fail-loud: exit 1, no fallback) if the developer agent is missing.

## First-time Setup

Run:

```text
/plugin-hive:multica-init
```

The command bootstraps Multica for the current project as a one-time setup
step. It is designed to be idempotent, so re-running it should refresh or
confirm the setup rather than corrupting local state.

Maintainers should point new adopters here before `/plugin-hive:kickoff`,
`/plugin-hive:plan`, or `/plugin-hive:execute` when they want the Multica substrate path.

## Legacy Execution Paths

Sandcastle and GH-Actions execution paths remain available for existing users
and for projects that already depend on them. Do not remove their docs or
runtime support as part of the Multica adoption story.

Those paths are now legacy primary-path framing. They are scheduled for
archival in the follow-on cleanup epic `sandcastle-adoption-followon`.

Until that cleanup completes, maintainers should:

- Keep Sandcastle and GH-Actions references accurate enough for existing users.
- Prefer Multica in new setup guidance.
- Avoid introducing new features that deepen the legacy path unless a release
  blocker requires it.

## References

- [README](README.md)
- [CHANGELOG](CHANGELOG.md)
- [.claude-plugin/plugin.json](.claude-plugin/plugin.json)
