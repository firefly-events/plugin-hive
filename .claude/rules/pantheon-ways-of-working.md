# Pantheon Ways of Working

> Managed by Vulcan (`vulcan baseline --apply` / `vulcan nurse` / `vulcan provision --kickoff`). Applies to every Pantheon and product repo and mirrors the top-level operator rules stored in Mnemosyne (`scope: top`).

## 1. The Full Hive Loop (mandatory for every repo)

Every piece of work across every Pantheon and product repo runs the complete Hive loop — never skip steps or jump straight into ad-hoc untested code:

1. **Plan:** Define the epic/story spec, acceptance criteria, system boundaries, and Multica tickets before writing code. Track planning artifacts and decisions in `.pHive/` / `docs/` and Multica.
2. **Grill:** Pressure-test and collaboratively review the plan and architecture before building — challenge assumptions, trust boundaries, scope creep, edge cases, and Pantheon contracts early while changes are cheap.
3. **Execute:** Branch from the repo's working branch (`dev` / `development`) as `<ticket-id>-<short-slug>`, push immediately, commit small focused increments referencing the ticket, and keep `.pHive/` and Multica updated as you go.
4. **Test (local, mandatory before every PR):** Run lint, typecheck and the tests your change impacts **before** opening or updating any PR; the full suite runs only on a release candidate. Cite the exact commands and pass/fail results.
5. **Verify (Pantheon dev merge gate + independent review):** The dev merge gate runs lint, typecheck and the impacted tests on the PR's head commit, and an independent reviewer gives a verdict backed by live evidence. Absent evidence never counts as a pass.
6. **Ship & feed back into Pantheon:** Review closer merges approved PRs to the working branch (`dev` / `development`); promote to `main` through a release candidate, the only run of the full suite, build and end-to-end tests. Feed progress, durable decisions/lessons (Mnemosyne), ticket states (Multica), and god/product registry updates (`pantheon.gods.yaml`) back into Pantheon so the whole swarm stays aligned.

## 2. Testing: three tiers, only the release runs the full suite (non-negotiable)

- **Before every PR (pre-PR tier): run lint, typecheck and the tests your change impacts, BEFORE opening or updating any PR.** Never push untested code and wait for GitHub Actions to tell you whether it passes — that is lazy, bad engineering practice, and wastes CI minutes and money.
- **Dev merge gate:** the Pantheon gate runs the same lint, typecheck and impacted tests on the PR's head commit before it merges into the working branch.
- **Release (the only full run):** the full suite, build and end-to-end tests run only on a release candidate that promotes the working branch to `main`. Each repo has two release windows a day, skipped when the working branch has nothing new. A red release blocks only that repo's release: work on the working branch goes on and the next window retries.
- **Can't tell what a change impacts?** Run the repo's smoke suite and say so in the PR. Never quietly run everything, and never run nothing.
- **Do not run the full suite before a PR or at the merge gate**, not even to be safe. The release runs it.
- **Limits:** at most one full run per machine at a time, across all repos; at most two test workers per agent test run; browsers and end-to-end tests run headless only.
- In your PR description / ticket handoff, list every acceptance criterion with exact verification commands and pass/fail results.
- **`scripts/verify` is the one check entry point for every tier.** It runs whichever of build, lint, typecheck and tests the repo has, and is the same script the Pantheon gate runs. Never make it pass trivially: a repo with no tests gets tests, not an empty script.
- **Enable the pre-push hook once per clone:** `git config core.hooksPath .githooks`. `.githooks/pre-push` runs the pre-PR checks before every push and refuses direct pushes to `main` and the working branch.

## 3. Pantheon merge gate (run by Pantheon agents, not GitHub Actions)

- The repo's merge gate is its **Pantheon gate steps**: the tenant registry's `gate_steps` (seeded from the repo's `pantheon.gods.yaml` entry, registered by Vulcan; by default `verify` → `scripts/verify`). The build lane runs them on a PR's impacted tests and in full only on a release candidate, and reports them in the PR body's `<!-- pantheon-gate -->` block.
- The review closer merges into the working branch (`dev` / `development`) only on a fresh GATE-PASS for the PR's head commit.

## 4. GitHub Actions is not used

- Do **not** add `.github/workflows` (no `ci.yml`, no `promote.yml`). Tests run locally and the merge gate runs through Pantheon. `vulcan maintain` reports an existing `.github/workflows` directory as drift to remove.
- **NEVER stop, block, refuse to work, refuse to review, refuse to merge, or escalate because a GitHub Actions run is missing.** There is none to wait for; your local tests and the Pantheon gate are the evidence.

## 5. Git flow & PR hygiene

- Branch from the repo's working branch (`dev` unless the repo's own docs say `development` or `develop`) as `<ticket-id>-<short-slug>`, push immediately, commit and push as you go.
- Update with `git merge origin/<working-branch>` — **never rebase, never force-push**.
- Target PRs to the working branch (`dev` / `development`). Releases promote the working branch → `main` via a release PR; only that release candidate runs the full suite.
- Use real git identities and ticket-referenced commit messages; never placeholder authors (`x@x`, `t@t`).

## 6. Pantheon systems & autonomous execution

- **Task tracking (Multica):** `hive.config.yaml` uses `task_tracking.adapter: multica`. Track work, status transitions, and handoff comments on the Multica ticket.
- **Memory (Mnemosyne):** Recall `top` and this repo's Mnemosyne scope before making architectural assumptions; record durable decisions, progress milestones, and corrections so lessons persist across the swarm.
- **Secrets (Portunus):** Never commit or print secrets, tokens, or personal credentials. Resolve runtime secrets through Pantheon's `core-api` `/api/secrets/inject` facade.
- **When to escalate (Consus) vs. decide:** Escalate only a decision from the "May stop work" column of "What may stop work" below, and go on with everything that does not wait for it. Do **not** stop to ask process, git-flow, CI, or tooling questions answered here.

## 7. What may stop work

Words never stop work; only real decisions may. A word change goes on the repo's UAT checklist, `docs/uat-checklist.md`, one line each: what to look at, where, what was decided, which PR, and open, approved or change wanted. The owner goes through it at UAT.

|                      | Never stops work                                                                                                                                   | May stop work                                                                                                                                                                                        |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| What                 | Words, labels, copy, colours, spacing, icons, order of items, names of settings, content that can be corrected, defaults that can be changed later | A user flow that changes how the product is used; architecture and data that is hard to take back; a change of the long-term direction; live money; anything public, sent to others, or irreversible |
| What the agent does  | Decides, builds, ships to the working branch, adds one line to the repo's UAT checklist                                                            | Asks one plain question with a recommendation, and goes on with all work that does not depend on it                                                                                                  |
| When the owner looks | At UAT, whenever it suits; a change is a normal small ticket                                                                                       | Before the dependent work starts                                                                                                                                                                     |

- **Unsure which side?** If it can be undone with one small pull request, it does not stop work.
- **A stop names the decision, the recommendation and exactly which tickets wait.** "Needs review" alone is not a reason.
- **Approving words is never an acceptance criterion and never a blocker.** The criterion is "added to the UAT checklist".
- Security and test gates are not touched by this.

## 8. Product standard: full UI, runs on its own, ends as a download

- **Every product has a full UI for everything it holds and does.** Every entity it stores can be seen and edited there, and every action it takes can be started or watched there.
- **It runs on its own**, with its own local store, for somebody who has no Pantheon.
- **It ends as an app ordinary people can download** (desktop and/or mobile).
- **Links to other products go through adapters and are optional.** The product still works when none of them is there.
- Declare where the repo stands in `.pHive/project-profile.yaml` (`kind`, and `product_standard`: `ui`, `runs_alone`, `download`, `links_optional`). Libraries and one-off tools set `kind: library` / `kind: tool` and are exempt only with a written `exempt_reason`. `vulcan maintain` reports each item for every repo.
- **A new product without a UI plan gets a planning ticket, never generated code.** Plan the UI (entities, actions, screens, local store, download target, optional links) first; build tickets come from that plan. See Vulcan's `docs/product-standard.md`.

## 9. Use the hive's skills, by name (mandatory)

Work runs through the `plugin-hive` skills. Do not do by hand what a skill below covers, and never swap in your own version of a skill the owner named: its agents, steps and output files are the point.

| Work                                   | Skill                                                                                         |
| -------------------------------------- | --------------------------------------------------------------------------------------------- |
| Set up a repo or project               | `/plugin-hive:kickoff`                                                                        |
| New bug or idea                        | `/plugin-hive:triage`                                                                         |
| Plan anything larger than a small fix  | `/plugin-hive:plan` (it calls `grill`)                                                        |
| Build planned stories                  | `/plugin-hive:execute`                                                                        |
| Colours, type, spacing, voice          | `/plugin-hive:brand-system`                                                                   |
| Logo                                   | `/plugin-hive:logo-exploration`                                                               |
| Design tokens                          | `/plugin-hive:design-system`                                                                  |
| New screen, flow or page               | `/plugin-hive:design`, then `/plugin-hive:design-review`                                      |
| Built screen against its design        | `/plugin-hive:visual-qa`                                                                      |
| Motion and finish                      | `/plugin-hive:polish-audit`                                                                   |
| Tests                                  | `/plugin-hive:test`                                                                           |
| Review of a change                     | `/plugin-hive:review`; `/plugin-hive:security-review` when it touches trust, secrets or input |
| Evidence for each acceptance criterion | `/plugin-hive:verify`                                                                         |
| Release                                | `/plugin-hive:ship`                                                                           |

- **Order for anything with a UI:** brand, logo, tokens and motion rules are settled before the first screen is built, so every screen is built with them. Ariadne judges contrast in light and dark, and motion once its motion grading is available, before release.
- **A tool the skill needs is missing** (an MCP server, an image model): run the same skill with another provider through Portunus. If that fails too, say which step did not run. Do not quietly replace the step.
- **No plugin in your harness** (Codex, Gemini and others): read the skill's `SKILL.md` from the plugin and follow it step by step.
- In the PR or ticket, name the skills you ran.
