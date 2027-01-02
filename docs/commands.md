# Every command

The [README](../README.md) covers the four you need first.

**Core workflow**
- `/plugin-hive:kickoff` — initialize Hive for a project
- `/plugin-hive:standup` — daily ceremony and blockers
- `/plugin-hive:triage` — capture and prioritize bugs/features
- `/plugin-hive:plan` — decompose work into agent-ready stories
- `/plugin-hive:execute` — run stories through implementation workflow
- `/plugin-hive:review` — structured code/PR review
- `/plugin-hive:test` — test swarm for coverage, execution, and bug routing
- `/plugin-hive:status` — active epics, story progress, and drift trend
- `/plugin-hive:ship` — cut a release: reconcile stories, author human-readable changelog prose (draft → operator review → write to `CHANGELOG.md`), verify version bump, run ship target. Changelog format rules live in [`hive/references/changelog-entry-format.md`](../hive/references/changelog-entry-format.md).

**Design & UI**
- `/plugin-hive:brand-system` — colors, typography, spacing, visual guide
- `/plugin-hive:design` — wireframes and design handoff
- `/plugin-hive:design-system` — W3C design tokens from brand system
- `/plugin-hive:design-review` — critique designs or implementations
- `/plugin-hive:polish-audit` — motion/delight opportunities after UI audit
- `/plugin-hive:visual-qa` — compare implementation against design briefs
- `/plugin-hive:logo-exploration` — generate logo directions and contact sheets. Needs an OpenAI key, and its image server doesn't start outside this repo yet ([#344](https://github.com/firefly-events/plugin-hive/issues/344))

**Marketing** _(consumer projects only — not invoked for Hive's own internal work)_
- `/plugin-hive:marketing-campaign` — changelog-driven launch campaign: marketing-strategist derives a campaign brief from what shipped, marketing-copywriter produces copy, ad-creative produces visual concepts and image-gen prompts
- **marketing-strategist** — positioning, audience segmentation, go-to-market strategy, and campaign brief authoring
- **marketing-copywriter** — ad copy, landing page copy, email sequences, social posts, taglines, and CTAs
- **ad-creative** — visual concept direction, creative briefs, and image-gen prompts for paid and organic channels

**Project intelligence**
- `/plugin-hive:context-snapshot` — JSON snapshot of epics, stories, triage, metrics
- `/plugin-hive:metrics` — dashboard of token and time metrics, if you turned them on
- `/plugin-hive:metrics-check` — post-merge metric verdicts
- `/plugin-hive:find-skills` — mine recurring patterns for new skills
- `/plugin-hive:write-skill` — scaffold a new skill from a brief

**Optional Integrations**
Add these only when you want the corresponding execution substrate:
- `/plugin-hive:multica-init` — one-time Multica execution substrate setup
- `/plugin-hive:sandcastle-gh-init` — GitHub Actions glue for Sandcastle execution

To run Sandcastle on your own machine, Codex needs its own sign-in file first. `sandcastle-gh-init` doesn't make it, and there is no slash command for it. Ask Claude to follow [the sandbox setup steps](../skills/hive/skills/sandbox-setup/SKILL.md), once per machine. You need `OPENAI_API_KEY` set.

Then set `execution.mode` in `hive.config.yaml` so `/plugin-hive:execute` uses that path.

**Used by other commands, or on their own**
- `/plugin-hive:security-review` — extra review for risky stories
- `/plugin-hive:verify` — checks claims against evidence
- `/plugin-hive:observe` — suggestions that never block
- `/plugin-hive:grill` — adversarial design stress-test, usually invoked by `/plugin-hive:plan`

## Testing

`/plugin-hive:test` writes and runs tests with your test framework, such as Playwright, Maestro, pytest or Jest.

It can also test by looking at the screen: a model finds the button in a screenshot and a real click lands there. That needs [SimMan](https://github.com/firefly-events/simman), a separate tool, and works for web pages only. Turn it on with `HIVE_TEST_MODE=actual`, or `test.mode: actual` in `hive.config.yaml`. Without SimMan, the result is "inconclusive".
