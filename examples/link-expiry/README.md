# One real run: link expiry

These files come from a run on 1 January 2027. Hive was adding one feature to `linkshort`, a 95-line link shortener made for this test. Files 1 to 5 are as Hive wrote them, except for a shortened folder path. File 6 is the Git diff of the code, tests and README. File 7 is its answer in the chat.

**What we asked for**

```
/plugin-hive:plan Add optional link expiry: POST /links accepts an optional ttlSeconds, and an
expired link answers 410 on the redirect and on stats. Links without it never expire. Also fix
the crash kickoff found: GET // stops the server.
```

| File | What it is |
|---|---|
| [1-research.md](1-research.md) | What the code does today |
| [2-challenge.md](2-challenge.md) | Another agent attacks the first draft of the design. **H1 is the crash nobody had asked about** |
| [3-design.md](3-design.md) | The design after that |
| [4-epic.yaml](4-epic.yaml) | The plan, in two stories |
| [5-story-survive-bad-input.yaml](5-story-survive-bad-input.yaml), [5-story-link-ttl.yaml](5-story-link-ttl.yaml) | Each story, with what has to be true at the end |
| [6-code.patch](6-code.patch) | The code and tests it committed |
| [7-review.md](7-review.md) | The review afterwards |

| Step | Time | New tokens | List price | Subagents |
|---|---|---|---|---|
| Kickoff | 1 min 22 s | 75,000 | $0.79 | 0 |
| Plan | 6 min 8 s | 271,000 | $3.21 | 2 |
| Execute | 12 min 56 s | 492,000 | $3.46 | 8 |
| Review | 4 min 44 s | 259,000 | $2.17 | 3 |
| **Total** | **25 min 10 s** | **1.1 million** | **$9.63** | **13** |

Times leave out the minutes we took to answer its questions. It also re-read 6.7 million tokens from cache. The price is what Claude Code reports; on a subscription it counts against your usage instead.

**What went wrong**

- `kickoff` commits nothing, and `plan` stops on uncommitted files. We committed by hand in between and told Git to ignore the files Hive keeps writing.
- The plan agreed to raise the version number. That never happened.
- Execute left some of its own record files uncommitted.
- Permission prompts were off for this run, in a sandbox. You would see them.

One run on a tiny project with no web page doesn't show how Hive does on a large codebase.
