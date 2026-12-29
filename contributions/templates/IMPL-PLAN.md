# Implementation plan: <project> #<iid> — <short title>

Path: <no MR — we open one | fix round on <author>'s MR !<mr> | our MR !<mr>, maintainer round>.
Existing MR consent before adding AI-generated code: <contributors, affirmative reply URL, date and scope | blocked pending consent | no existing MR>. Record the user's own consent for their sole contribution. Check for other contributors on the issue, even for an MR the user opened.
Announcement on another contributor's MR: <posted by user at Checkpoint B, note ID | pending | not applicable>. An announcement does not establish consent.
Module: `<path>` · API: `https://git.drupalcode.org/api/v4` (literal; a preset `DRUPALCODE_API` value replaces it, never the variable; reuse verbatim in every command). Tooling: <php / ddev / composer — one check>.
Base: `<sha>` on `<branch>` (pinned <date>) → target `<target>`. Rollback ref: `backup/<iid>-<shortsha>` (local, never pushed). Snapshot: `pre-<iid>`. Tier: <small|medium|full>.
Reviewers: plan-review=<id> · secondary=<id> · plan-vs-diff=<id> · final-adversarial=<id> · confirmation=<id>
Keep the line above exactly in that one-line `role=id · role=id` form (ids from `scripts/contrib/reviewers.sh`, `unresolved` for roles no client can run here — list those under Not covered; no table, no prose) — graders and the statement's fact checklist parse it.
Baseline suites at base: <suite → counts>. CI matrix the module opts into: <previous major / max PHP / …> — green there is the definition of done for compatibility, not the local run.
Review guide: <none | blob at commit (branch)>. Supported cores: <`core_version_requirement` at base; each **Also for** branch>.
Related review docs (fix round): `LEDGER.md` findings <F1…Fn>; acceptance items below cite them.

## Acceptance ledger
- **A1** <what the MR must do> — proven by <test name / check>. [from issue text | from review F<n>]
- **A2** …

## Scope fence
- Out of scope per the issue: <list>.
- Ours: <things we will not touch, with reason>. Anything outside the fence → follow-up issue, never this MR.

## Definition of done
Per stage: (a) the stage's repro no longer reproduces live; (b) its test fails at base / with the hunk reverted and passes with the fix; (c) touched suites + phpcs + phpstan + cspell green; (d) docs updated where behavior is user-visible.
Overall: full suites at head, live replay of the baseline repro, invariants for the type, `plan-vs-diff` clean, `self-authored` adversarial converged, CI matrix green, MR text through its checks.

## Stages (ordered by risk: certain/small/isolated → design-adjacent → test-only → docs)

<!-- Every stage is numbered `### Stage N — …` (docs and test-only stages included) and carries all of Change / Test / Verify / Risk; when nothing is executable, write `**Test:** n/a — <why>` and `**Verify:** n/a — <why>` rather than omitting the line. -->
### Stage 1 — <A-ids> <title>
**Change:** <files, functions; what moves, what stays>.
**Test:** <suite/class::method> — asserts <…>.
**Verify:** reverse-mutation (<how>); live: <command → expected>.
**Risk:** <what could be wrong> — settled by <command>, not by reasoning.
**Design note for the author/maintainer:** <only if deviating from the issue's stated approach>.

<!-- Repeat the full stage block for work requiring independent verification or rollback.
For Small work, one stage can cover multiple A-ids. Include a test and expected result
for each behavior. List related docs and lint checks in the applicable stage. -->

## Stage results (filled as stages complete)

Cite the summary label and sanitized outcome for each run. Raw captures stay in `evidence/local/`.
| Stage | Commit | Test | Mutation | phpstan/cspell/phpcs | `secondary` review | Notes |
|---|---|---|---|---|---|---|
| 1 | `<sha>` | <name> pass | fails at base ✓ | ✓ | <n> claims / <m> reproduced / <k> dropped | |

## Integration
- Full suites head vs base: <counts>; regression vs pre-existing: <…>.
- Live replay of the baseline repro: <no longer reproduces ✓>.
- Invariants (contributions/reference/invariants.md, type <…>): <line → ✓/✗>.
- Dependencies and provenance (invariants.md): <line → ✓/✗>; new files confirmed at B free of pasted non-GPL code.
- Manual pass (user-facing only): `MANUAL-TESTS.md` parts <…>.
- `plan-vs-diff`: implemented <…> / missing <…> / out of scope <…> → <removed | follow-up #…>.
- `self-authored` rounds: secondary <claims/reproduced/dropped>; final-adversarial <corrections>; confirmation <n changes per round, two rounds at most>.
- Push `<sha>` → pipeline <url>: <jobs green across the matrix>; local vs CI discrepancies: <none | …>.

## Rollback
`git branch backup/<iid>-<shortsha>` holds the pre-work state; restore specific files/commits from it. `git reset --hard` only with explicit approval. Snapshots untouched by any stage.
