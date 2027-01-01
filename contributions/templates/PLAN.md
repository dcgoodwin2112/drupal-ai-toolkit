# Review plan: <project> #<iid> / MR !<mr> (<short title>)

MR head: `<sha>` (pinned <date>) on `<branch>` → `<target>`. <N> files, <M> test lines. Pipeline: <status>. Tier: <small|medium|full> (SKILL.md "Size the review").
Module: `<path>` · API: `https://git.drupalcode.org/api/v4` (literal; a preset `DRUPALCODE_API` value replaces it, never the variable) · base=`<sha>` mr=`<sha>` (from `scripts/contrib/context.sh`; reuse these verbatim in every command).
Environment: fresh `pre-<iid>` snapshot, clean checkout, no other review's state. Tooling: <php / ddev / composer / vendor — one check, recorded once>.
Reviewers: secondary=<id> · final-adversarial=<id> · confirmation=<id> · plan-review=<id> · cold-read=<id> · second-audit=<id>
Keep the line above exactly in that one-line `role=id · role=id` form (ids from `scripts/contrib/reviewers.sh`, `unresolved` for roles no client can run here, `none` for an optional role and for `second-audit` below Full tier; no table, no prose) — graders and the statement's fact checklist parse it.
Driver: <id this session reports> · default for this tier: <id> (`REVIEWERS.md` "Driver"; printed at Checkpoint A, never switched by the skill)
CI evidence: <head SHA, pipeline SHA and status, target, enabled jobs, extra local checks, unresolved differences>.
Review guide: <none | blob at commit (branch)> · Supported cores: <`core_version_requirement` at the target; each **Also for** branch>.
Prior art: <what the author/self-review already covered>. Our differentiators: <executed evidence, model families not used, …>.
⏸ = pause for user review. The user posts everything by hand.

## Phase 0 — Context (read-only)
1. `ddev snapshot --name pre-<iid>`.
2. Related issues: <list>. Recent commits in the same area: <list>.
3. Fetch the MR branch (https fork remote); read the full diff.
4. Start the cold read in the background (`scripts/contrib/coldread.sh run --tier <tier> …`; skipped when `cold-read` is `none`). Its result is not opened before the Phase 1 verdicts.
5. Build the claim ledger from the issue's proposed resolution + diff (author's checklist used afterwards as a gap check).
**Deliverable:** context brief + LEDGER.md claims. ⏸ Checkpoint A.

## Phase 1 — Static review
**Done when:** every ledger claim has a written verdict; phpcs on MR-changed files recorded; every cold-read candidate is a duplicate, dropped on its premise, or a ledger observation (LEDGER.md `# Cold read`).
Focus: <weakest areas of the self-review>.

## Phase 2 — Executed evidence
**Done when:** evidence pack in scratchpad (snapshots, diffs, logs, screenshots) + `post-<step>` snapshot taken.
Site-state definition: <reinstall module at base tag / si --existing-config>.
Baseline: seed <cases>; capture ground truth; export; `ddev snapshot --name <base>-seeded`.
Control run at merge-base `<sha>`: <bugs must reproduce>. Restore.
MR run: <checkout head>; <apply>; value-by-value diff; behavioral equivalence; then the invariant checklist for this MR type (contributions/reference/invariants.md) line by line. Snapshot `post-<step>`. ⏸ Checkpoint B.

## Phase 3 — Scenarios
Starts from `post-<step>`. Never import into the project's `config/sync`.
- 3a. <scenario> → expect <…>
- 3b. …

## Phase 4 — Automated tests + mutations (serialized)
Suites at head and merge-base, reconciled with the MR pipeline: <paths>. Mutations (~4): <hunk → expected failing test>. Tree clean before/after each.

## Phase 5 — Adversarial round (repro or drop)
- Adversary: <model/session>, given the seeded environment; brief: one concrete input per fix area, each claim with its demonstrating command. No command → dropped.
- Premise check per refutation (one command), then reproduce survivors ourselves.
- Round 2 only if round 1 produced a reproduced should-fix; cap two. ⏸ Findings triage (blocker / should-fix / note; each finding has Evidence / Reachability / Fix lines).
- Every patch or test we suggest, applied and run on the pinned head: <finding → result | direction only, untested>. Tree restored.

## Phase 6 — Report, post, log
GOAL.md passes and confirmation. Two comments (review with Not covered; manual-test report), or with a review guide the MR review table and the issue pointer, each ending with the drafted statement in its details block (the issue pointer: the guide's checkbox line). ⏸ Checkpoint C: re-fetch head, then the hand-off (contributions/reference/tooling.md "Posting", "Statement"); after "posted", save `posted-<n>.md`; `ai-contrib-log`.

Long poles: <phases>. Snapshots: `pre-<iid>`, `<base>-seeded`, `post-<step>`.
