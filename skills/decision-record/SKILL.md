---
name: decision-record
description: Architecture decision records (MADR 4 + Pantheon front-matter profile) keyed by ticket. Plan flags significant stories, the grill debate becomes a proposed record with evidence citations, execute commits it on the story branch, ship flips it to accepted with the merged PR and writes superseded-by. Atomic; called from /plan, /execute and /ship.
---

# Hive Decision Record

Keeps the *architectural* "why" of a story in the repo, next to the code that carries it out. A record is a MADR 4 file in `docs/decisions/` with the Pantheon front-matter profile. Its id is the story's ticket key (e.g. `PANT-1252`), so parallel agent branches never collide on a number. Consus stays the operational decision surface: a Consus verdict can *produce* a record, but it never *is* one.

All mechanics run through one stdlib Python helper, which prints JSON and exits non-zero on a refusal:

```bash
python3 hive/lib/decision_record.py flag     --story <story.yaml>             # plan
python3 hive/lib/decision_record.py draft    --spec <spec.json> --dir docs/decisions   # after grill
python3 hive/lib/decision_record.py validate docs/decisions --require-evidence   # execute
python3 hive/lib/decision_record.py accept   docs/decisions/<ID>-<slug>.md --pr <merged PR URL>   # ship
```

**Input:** `$ARGUMENTS` is `<mode> <target>`: `flag <story.yaml>`, `draft <story.yaml>`, `commit <story.yaml>` or `accept <story.yaml> <pr-url>`. `/plan`, `/execute` and `/ship` call it with these arguments. An operator can run any mode by hand.

## Skill Preamble

See [`hive/references/skill-prelude.md`](../../hive/references/skill-prelude.md) — kickoff gate (initialization check) + persona / config / memory loading + project CONTEXT.md load.

If the kickoff checks pass, proceed silently.

## The profile

Front matter must match `schemas/decision-record.schema.json` in mdostal/pantheon-v2 (PANT-1745). A copy is vendored at `tests/fixtures/decision-records/`, and `tests/test_decision_record.py` fails when the helper drifts from it.

| Field | Rule |
|---|---|
| `id` | Ticket key. Equals `ticket`. A date slug (`2026-07-26-embedded-sqlite`) only for historical records with `ticket: null` |
| `status` | `proposed` → `accepted`; also `rejected`, `deprecated`, `superseded` |
| `date` | `YYYY-MM-DD`, a real calendar date |
| `ticket`, `repo` | `PANT-123`, `owner/name` |
| `prs` | Pull request URLs. Empty until ship |
| `supersedes` / `superseded-by` | Record ids. Ship writes `superseded-by` into the older record |
| `epic`, `consus_decision`, `decision-makers`, `consulted`, `informed` | Optional. decision-makers = operator + deciding agent; consulted = grill reviewers / quorum; informed = board watchers |

The body is the MADR 4 minimal template plus two required sections: **Considered Options** (what was rejected) and **Confirmation** (how verify checks compliance). It also gets **Pros and Cons of the Options** and an **Evidence** list. Unknown front-matter keys are refused.

## Process

### Mode `flag` (called by `/plan` Phase C, per story)

1. Run `flag --story <story.yaml>`. It reads `files_to_modify`, `context.key_files`, the title, the description and `design_decisions`, and applies the significance checklist:
   - **contract-change**: `contracts/`, `schemas/`, `*.schema.json`, OpenAPI, `.proto`, or the text names a contract / breaking / wire-format change
   - **new-dependency-or-god**: a dependency manifest (`package.json`, `pyproject.toml`, `requirements*.txt`, `go.mod`, `Cargo.toml`), `pantheon.gods.yaml`, `plugins.manifest.yaml`
   - **security-boundary**: auth (as a path segment: `auth/`, `oauth_client.py`, `jwt-verify.ts`, not `authors.md`), permissions, secrets, credentials, middleware, RBAC/ACL, CI workflows, sandboxing
   - **irreversible-migration**: `migrations/`, `*.sql`, or the text names an irreversible, data or schema migration
2. If `significant` is false, write nothing. Most stories have no record, and that is the point: the gate is strict to avoid record bloat.
3. If `significant` is true, add this block to the story YAML. Copy the helper's `reasons` verbatim:

   ```yaml
   decision_record:
     required: true
     reasons:
       - {reason: contract-change, evidence: "files_to_modify: contracts/l2/decision-surface.ts"}
     path: null        # set by draft
     status: pending   # pending -> proposed -> accepted
   ```

   A planner may override a false positive with `required: false` plus `override_reason:`. A false negative can be forced the same way with `required: true`.

### Mode `draft` (called by `/plan` right after the story's ticket key exists, from the grill debate)

Grill already argues about the options (`skills/grill/SKILL.md`), so the record is a by-product of that step. Draft runs once the ticket key is known: after Phase D publishes to the tracker, or from the story's own `ticket:` field. Without a key, it defers to `commit`.

1. Read the grill-record (`.pHive/epics/{epic-id}/docs/grill-record.md`) and the revised design-discussion for the tension this story resolves.
2. Write a spec JSON in the epic's docs folder (`.pHive/epics/{epic-id}/docs/decision-specs/<story-id>.json`):

   ```json
   {
     "ticket": "PANT-1900", "repo": "mdostal/pantheon-v2", "epic": "decision-records",
     "title": "Key decision records by ticket",
     "context": "Problem statement, two to four sentences.",
     "drivers": ["optional"],
     "options": [
       {"name": "Ticket key ids", "pros": ["never collide"], "cons": ["..."]},
       {"name": "NNNN sequential ids", "pros": ["..."], "cons": ["collide across worktrees"]}
     ],
     "chosen": "Ticket key ids",
     "because": "the deciding reason.",
     "consequences": ["optional"],
     "confirmation": "The check verify runs, e.g. `npm run check:decisions` fails on a mismatched id.",
     "evidence": ["scripts/check-decision-records.mjs:36 rejects id != ticket", "https://github.com/adr/madr/issues/28"],
     "supersedes": [], "consulted": ["grill"]
   }
   ```

3. **Every claim cites evidence.** Each `evidence` item needs a `path:line`, a `` `$ command` -> result ``, or a URL. AI drafts can invent plausible rationale that was never the real reason. When a claim has no citation, cut it or go get the evidence. Never make one up.
4. Run `draft --spec <spec.json> --dir docs/decisions`. The helper refuses a draft that has an uncited evidence item, fewer than two options, a chosen option that is not among them, a missing Confirmation section, or a `supersedes` id with no record. It also refuses to overwrite a record that is no longer `proposed`. Fix the spec and re-run. Re-drafting a `proposed` record updates it in place.
5. Set `decision_record.path` to the returned path and `decision_record.status: proposed` in the story YAML.

### Mode `commit` (called by `/execute`, on the story branch)

1. If the story has `decision_record.required: true` and `path` is null (no ticket key at plan time), run `draft` now with the story's ticket key.
2. Run `validate <path> --require-evidence`. A failure blocks the story's commit: fix the record, not the gate.
3. Stage the record with the story's code, so it lands in the same commit or a sibling commit on the same branch: `git add docs/decisions/<ID>-<slug>.md`, subject `[<story-id>] docs(decision): <title> (<ID>)`. The record ships in the story's PR. It is never pushed straight to the base branch.
4. Add the PR body line from the build-lane PR contract (`docs/build-lane-pr-contract.md` §1.2 in pantheon-v2): `Decision record: <https://github.com/OWNER/REPO/blob/COMMIT_SHA/docs/decisions/RECORD.md>`. Use the full SHA of the commit that added the record.
5. Verify (the review step) rejects a record whose Confirmation section can't be checked against the diff.

### Mode `accept` (called by `/ship` after the PR merges to the base branch)

1. For each shipped story with `decision_record.status: proposed`, run `accept <path> --pr <merged PR URL>`. The PR must already be merged. An open PR is not acceptance.
2. The helper sets `status: accepted` and appends the PR to `prs[]`. For every id in `supersedes`, it sets the older record to `status: superseded` with `superseded-by: <this id>`. It is idempotent. It refuses a record that is not `proposed`, a non-PR URL, a missing superseded record, and an older record that is already superseded by a different id. Nothing is written on a refusal.
3. Commit the changed files listed in `changed` on a branch and open a PR to the base branch: `docs(decision): accept <ID>`. Then set `decision_record.status: accepted` in the story YAML.
4. Mnemosyne picks the change up through its `docs/decisions` ingest (PANT-1748): `proposed` maps to provisional, `accepted` to confirmed, and superseded records drop out of default recall.

## What this skill is NOT

- **Not Consus.** Operational verdicts (pick A/B, unblock a ticket) stay in Consus. This skill records architectural rationale only.
- **Not a numbering tool.** No `NNNN-` ids. The ticket key is the id.
- **Not a template filler.** Optional MADR sections stay out unless the debate produced content for them. Records with no evidence are refused, not padded.
- **Not binding on its own.** Accepted records are binding context and proposed records are context. An agent that finds an accepted record outdated proposes a superseding record on its own ticket. It does not silently work around the old one.

## See also

- [`hive/lib/decision_record.py`](../../hive/lib/decision_record.py) — the helper (flag / draft / validate / accept)
- [`tests/test_decision_record.py`](../../tests/test_decision_record.py) — behaviour and profile-conformance tests
- [`skills/grill/SKILL.md`](../grill/SKILL.md) — the option debate a draft is built from
- [`skills/plan/SKILL.md`](../plan/SKILL.md) Phase C — calls `flag` and `draft`
- [`skills/execute/SKILL.md`](../execute/SKILL.md) step 6h — calls `commit`
- [`skills/ship/SKILL.md`](../ship/SKILL.md) step 8 — calls `accept`
- MADR 4: <https://adr.github.io/madr/>
