<!-- markdownlint-disable MD033 -->
<p align="center">
  <img src="assets/hive-logo.svg" width="140" alt="Hive logo — pointy-top hex with adjacent cells forming">
</p>
<!-- markdownlint-enable MD033 -->

# Hive

> **Composable substrate for the agentic SDLC — user-directed, disciplined, kickoff to ship.**

A Claude Code plugin. You ask for a feature. Hive writes a plan, has other agents look for holes in it, and asks you about what they find. Then agents build it, test it and review it on a branch.

We asked for links that expire and a fix for one crash. Before any code was written, Hive found a second. It also saw that its own planned tests would still pass if 60 seconds became 60 milliseconds. [Read the real plan, the challenge, the code and the review](examples/link-expiry/).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/plan-catch-dark.png">
  <img src="assets/plan-catch-light.png" width="860" alt="Hive's first plan said no other path could crash the server. Another agent found one: a link to https://example.com/日本. The main session agreed, and after the fix all 25 tests pass.">
</picture>

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-2.16.0-green.svg)](.claude-plugin/marketplace.json)

## Install

You need Claude Code 2.1.217 or newer, signed in. Inside Claude Code, run:

```
/plugin marketplace add firefly-events/plugin-hive
/plugin install plugin-hive@plugin-hive
```

Then, in your project:

```
/plugin-hive:kickoff
```

Before you plan, add these lines to `.gitignore` and commit everything. `plan` stops if it finds uncommitted files, and Hive writes these on its own:

```
.pHive/interrupts/
.pHive/session-effort.txt
.pHive/agent-complete/
.hive-task-status.json
```

Now build something:

```
/plugin-hive:plan Add optional link expiry
/plugin-hive:execute link-expiry
/plugin-hive:review feat/link-expiry
```

`link-expiry` is the name `plan` gave this plan. Use the one it gives you.

| Command | What happens |
|---|---|
| `kickoff` | Reads your code and asks how you like to work. Once per project |
| `plan` | Writes a design, has other agents challenge it, asks you the open questions, then splits the work into small stories |
| `execute` | For each story: a developer, a tester and a reviewer, then a commit. Stories flagged as risky during planning can also get a security reviewer |
| `review` | Checks the branch you name and lists problems with file and line. With no name, it only looks at uncommitted changes |

There are [more commands](docs/commands.md) for bugs, releases, design and testing.

## What a run costs

This is the example above, on a 95-line project, on 1 January 2027:

| | |
|---|---|
| Time | 25 minutes, plus our answers to its questions |
| Agents | 13 |
| Tokens | 1.1 million new, 6.7 million re-read from cache |
| List price | $9.63. On a subscription it counts against your usage |
| Result | 25 of 25 tests pass, 20 of them new |

A bigger feature will cost more. [Full table, and what went wrong](examples/link-expiry/README.md).

## When not to use it

- **Small changes.** Ask Claude Code directly. It's faster and much cheaper.
- **You want to watch your usage closely.** Hive starts many agents.
- **You don't want extra files in your repo.** See below.

## Good to know

- **Run your own tests before you merge.** Hive's agents report on their own work, and in the default mode no program checks that they did it. An agent that failed can be recorded as a success.
- **It writes to your repo.** `kickoff` adds `hive.config.yaml` and a `.pHive/` folder. `plan` makes a branch, commits its plan and adds lines to `.gitignore`.
- **It also writes in projects where you never ran `kickoff`.** While the plugin is on, each turn leaves a small file in `.pHive/interrupts/` that says `forced_stop`, even when nothing was interrupted. That's a bug.
- **It keeps notes outside your repo**, in `~/.claude/hive/`, shared by your projects.
- **No usage data goes to us.** We found no code that sends any, and the optional metrics stay in `.pHive/metrics/`. Your code goes to Anthropic, as it always does with Claude Code.
- **Two bundled tool servers need Node.js**, for images and for Multica. Claude Code from the native installer brings no Node; without `node` on your `PATH` both show as failed. The four commands above don't need them. The Multica server lists no tools until [Multica is set up](docs/multica.md).

## Remove it

```
/plugin uninstall plugin-hive@plugin-hive
/plugin marketplace remove plugin-hive
```

Restart Claude Code. Then, in every project you opened while Hive was on, delete `.pHive/`, `hive.config.yaml`, `.hive-task-status.json` and the lines added to `.gitignore`. Keep or delete the `feat/` branches it made; your code is on them. Delete `~/.claude/hive/` if no other project uses it.

## Options

- **Codex:** have OpenAI's Codex write the code while Claude plans and reviews. Needs the Codex CLI and an OpenAI sign-in. Its setup notes say macOS only for now. Set `agent_backends` in `hive.config.yaml`.
- **Multica:** run the agents on a [separate worker](docs/multica.md).
- **Your own agents, skills and workflows:** they're Markdown and YAML files. See [Contributing](CONTRIBUTING.md).

## Inspirations

Hive stands on the shoulders of the agentic-engineering community. We borrow patterns and posture from camps that came before us:

- **[IndyDevDan](https://www.youtube.com/@indydevdan)** — agentic engineering as a _practice_; videos, principles, taste
- **[QRSPI](https://github.com/matanshavit/qrspi)** — 8-phase Claude Code workflow (Question · Research · Structure · Plan · Implement); builder workflows and real-world patterns
- **[BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)** — structured multi-agent methodology and role taxonomy
- **[archon](https://github.com/coleam00/archon)** — orchestration runtime and agent-execution patterns
- **[Matt Pocock](https://www.mattpocock.com)** — atomic-skill design: composable, single-purpose, well-named units of capability
- **[Andrej Karpathy](https://karpathy.ai)** — the intellectual current of software 2.0/3.0

We don't compete with them; we synthesize, in a specific shape, on a specific surface (Claude Code), and put it in the open. Where their patterns show up in Hive, the credit travels with the claim.

## More

[Every command](docs/commands.md) · [Website](https://firefly-events.github.io/plugin-hive/) · [Changelog](CHANGELOG.md) · [Apache 2.0](LICENSE)

Built at [Firefly Events](https://ff.events), where we use it on our own products.
