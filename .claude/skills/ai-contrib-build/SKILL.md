---
name: ai-contrib-build
description: Implementation workflow for Drupal AI initiative issues on git.drupalcode.org — fixing a bug, adding a feature, or running a fix round on someone else's MR — with the evidence discipline of ai-contrib-review applied to authoring (acceptance ledger from the issue, reviewed staged plan, baseline reproduction before any fix, reverse-mutated tests, CI-parity lint per stage, self-authored adversarial pass before publishing). Loads when the user invokes it by name (ai-contrib-build), says they want to work on, fix, implement, or pick up a Drupal AI issue or a sprint-radar "Pick up" item, or asks to push fixes onto an MR under review. Owns claim/fork/branch/MR mechanics for git.drupalcode.org; routes hours logging to ai-contrib-log.
---

# AI contrib build

Run commands from the toolkit. Before opening records, resolve `DATA` once with `python3 scripts/contrib/data_dir.py --init` and use its printed path throughout. Stop on errors. In an eval sandbox DATA is the sandbox root. Keep the schema, templates, references, skills and module checkouts in the toolkit. Only a separate private Git checkout at DATA may receive record commits. Never stage records in the toolkit. Use `$DATA/contributions/issues/<iid>` for all working docs, scripts, drafts and reviewer outputs. Resolve DATA after the initial context call.

Principle: **execution finds bugs; unexecuted reasoning introduces errors.** For an author: reproduce before fixing, reverse-mutate before trusting a test, CI matrix before claiming green, other-family review before same-model review. Mechanics (fork, remote, branch, MR, retarget, CI parity, AI Compliance box, statement): [contributions/reference/tooling.md](../../../contributions/reference/tooling.md). Invariants by MR type: [contributions/reference/invariants.md](../../../contributions/reference/invariants.md). Templates: [contributions/templates/](../../../contributions/templates/) (`IMPL-PLAN.md`, `MR-TEXT.md`, `MANUAL-TESTS.md`). Reviewer roles: `REVIEWERS.md`, resolved with `scripts/contrib/reviewers.sh`.

## Approval boundaries

| Checkpoint | Before | Approves |
|---|---|---|
| A | the user's first issue post (assign, ETD comment, fork — all posted by hand, tooling.md "Posting") | acceptance ledger, scope fence, tier, plan-reviewed staged plan, resolved roster |
| B | the user's first push / MR creation (the user runs every push: tooling.md "Author mechanics") | the local diff, tests, and MR text including the AI Compliance box (exactly one; fix round on someone's MR: no MR description of ours — the author's box stays theirs, our disclosure is the announcement and the post-push statements); each stage's why, stated by the user in one sentence (the MR text's `why:` clauses); per new file, nothing pasted from a non-GPL-compatible source; the drafted statements for what B publishes — the MR description on a project without an AI Compliance section, and on a fix round the announcement comment — edited by the user before they post |
| C | handing the user the comment text and label lines to post, other than the fix-round announcement approved at B | final comment text with its drafted statement (tooling.md "Statement") |

After B, the user performs each push and updates the MR description after checking the pipeline for the published revision. Re-open A for anything outside the scope fence. Never merge or RTBC our own work. The only label to suggest is `state::needsReview`.

## Size the work

| Tier | When | Shape |
|---|---|---|
| Small | bounded change, no schema/update/API surface | one stage by default, covered by the final `self-authored` pass |
| Medium | config, plugins, behavior with tests | stages + per-stage `secondary` review + invariant scenarios |
| Full | update path, config transform, public API, security | everything, all checkpoints, `plan-review` before A |

## Stage 0 — Scope and guardrails (local only)

- **Working docs** in `$DATA/contributions/issues/<iid>/` (`<iid>` is the issue id, never the MR number; shared with a review of the same issue), from the templates: `IMPL-PLAN.md`, `MR-TEXT.md`, `MANUAL-TESTS.md`, `scripts/`. Follow [evidence collection](../../../contributions/reference/evidence.md). Use `python3 scripts/contrib/evidence.py capture <iid> <label> -- <command> ...` for control, test and mutation runs. Keep raw logs, environment dumps, HTML, cookies, bodies, screenshots and reviewer JSON in ignored `evidence/local/`. Only stage reviewed `evidence/<label>.summary.json` files as evidence. Write sanitized results in the stage results, never raw excerpts. Run the evidence check against the private index before a record commit.
- `scripts/contrib/context.sh <project>#<iid>` first — issue, description, **every** MR referencing the issue (open, merged, or closed) with head SHAs, latest returned pipeline for each head, notes, in one call (`--no-notes` without glab auth; never query `merge_requests` separately afterwards); then related issues. Copy `Module` path, `API`, and `base` SHA into the `IMPL-PLAN.md` header and reuse them verbatim in every later command. Write into `IMPL-PLAN.md`: the **acceptance ledger** (A1…An, each with the test or check that proves it; on a fix round cite the review's F-ids) and the **scope fence** (the issue's out-of-scope list plus our own exclusions).
- For an existing MR, stop before adding AI-generated code until the contributors on the issue have explicitly consented to the proposed AI-assisted changes. Record the reply link and scope in IMPL-PLAN.md. If the user is the only contributor, record their explicit consent and scope. If authorship is unclear, confirm it first. Access, silence and an announcement do not grant consent.
- Path: **no MR** → the user opens one · **someone's MR, fix round** → push access on their fork, one commit per finding, a design note to the author for any deviation from their approach, an announcement before the first push (Checkpoint B; consent record in `IMPL-PLAN.md`: tooling.md "Author mechanics") · **our MR, maintainer round** → delta protocol below. Record which.
- Pin base SHA and target branch; `git branch backup/<iid>-<shortsha>` (local, never pushed); clean tree — a pre-existing working-tree deviation (a deleted or modified file that is not ours) is **recorded in the plan and left in place**, never stashed, restored, or checked out: it is evidence about the environment, and parking it hides it from the review; `ddev snapshot --name pre-<iid>`; baseline suite counts at base; `scripts/contrib/reviewers.sh --available <comma-separated-ids> --driver <fable|opus>` → the one-line `Reviewers:` form in `IMPL-PLAN.md` (`REVIEWERS.md` "Invocation"). Note the module's CI matrix (`OPT_IN_TEST_*` in its `.gitlab-ci.yml`).

- Start setup commands with the executable so shell permissions match. Reuse the configured environment and the literal module path in `git -C <module>`. Pass the available reviewer IDs as one argument, using `--available ''` when none are available.
- Call budget: Stage 0 ≤ 6 tool calls (`context.sh <project>#<iid> [--mr <iid>]` once · `reviewers.sh` once · pin + backup branch + snapshot in one command, always `git -C <module> …` (never `cd` into the module — a failed `cd` chain costs a repeat) · one environment check `command -v php ddev composer; ls vendor/bin | head`, whose result is final and recorded in the plan · baseline suite counts); Stage 1 ≤ 4. Script usage is complete here and in tooling.md: no `--help`, no reading script sources or shims, no `lookup.sh` after `context.sh`, no re-probing the environment. Read changed files once (one `git show base:<path> mr:<path> …` or the Read tool, not both). Never a shell call per file or per endpoint.

## Stage 1 — Plan (local only)

- For Small work, group related acceptance items that can be verified and rolled back together. Name the test and expected result for each behavior. Split stages when a change needs independent verification or rollback. Keep related docs with the change unless they need a separate check.
- Stages ordered by risk: certain, small, isolated first; design-adjacent next; test-only and docs last. Each stage — numbered `### Stage N`, docs and test-only stages included: **change** (files, functions), **test** (name, assertion; `n/a — <why>` when nothing is executable, never omitted), **verify** (reverse-mutation + live replay; same `n/a` rule), **risk** (what could be wrong and the command that settles it). Definition of done per stage and overall; rollback.
- `plan-review` role on `IMPL-PLAN.md`; apply accepted findings.
- ⏸ **Checkpoint A.** Then the external writes: `/do:assign me`, ETD comment, `/do:fork` if no fork exists, https remote `<project>-<iid>`, branch `<iid>-<slug>` from the target branch (tooling.md "Author mechanics"). A material plan change later re-opens A.

## Stage 2 — Baseline

- Bug: reproduce at base with a sanitized command and a private output capture. Feature: write the failing test first and capture the failure. Update paths and transforms: seed + snapshot per the review skill's Phase 2 recipe, so the live replay is repeatable.

## Stage cycle (each stage in `IMPL-PLAN.md`)

1. Implement the change.
2. Write or extend the test.
3. **Reverse-mutate**: the test fails at base or with the fix hunk reverted, passes with the fix. A test that passes both ways is not evidence.
4. **CI parity on changed files**: touched suites; `ddev composer cs`, `ddev composer stan -- <module>`, `ddev composer spell -- <module>`; the invariants this stage can affect. Test modules need metadata the CI matrix accepts (`core_version_requirement`, package Testing).
5. Medium/full: `secondary` role on the stage diff (scoped to its paths). Findings are claims — reproduce or drop with one line of evidence.
6. Commit `Issue #<iid>: <stage>` with the default git identity (tooling.md "Author mechanics", Commit identity); log the stage row in `IMPL-PLAN.md` (test, mutation result, lint, review outcome).

### Optional offline checks

For long sanitized reports, you may cross-check counts and first locations with `scripts/local-ai/ask.sh lint --facts-only report.json` on each revision separately. Retain mutation and fixed-run evidence. Use `scripts/local-ai/ask.sh trace --facts-only trace.txt` for printed markers only, or `scripts/local-ai/ask.sh thread --facts-only context.json` for attribution from an existing complete JSON export. [Formats and limits](../../../contributions/reference/local-models.md#extract-source-facts-before-drafting).

Skip unavailable inputs. Never refetch or reshape logs. Keep output in private `evidence/local/`. On failure, inspect the original. Verify exit status, cause, head pipeline, consent and approvals independently.

## Integration (local)

- Full suites at head and base (regression vs pre-existing). Live replay: the baseline repro no longer reproduces; every acceptance item ticked with evidence. Full invariant checklist for the type plus Dependencies and provenance. `MANUAL-TESTS.md` + hybrid browser pass for user-facing changes.
- `plan-vs-diff` role against `IMPL-PLAN.md` and the scope fence: out-of-scope hunks removed or moved to a follow-up issue.
- `self-authored` order: `secondary` on the full diff (other family), then `final-adversarial` (fresh context, evidence-required brief; full tier adds "one concrete input per fix area that breaks it") on the diff **and** the MR text; reproduce survivors; cap two rounds.
- `MR-TEXT.md`: problem, what changed per stage (A-ids → stages → tests, each with its `why:`), how verified, **Not covered**, the AI Compliance box (or, without the section, the statement slot). Run its text checks; `confirmation` role at zero changes.
- ⏸ **Checkpoint B.**

## Publish

- Pre-push: remote is https, branch targets the issue's target branch, no `backup/` refs, tree clean, `git log --format='%an <%ae>' <base>..HEAD` shows only the default identity. Fix round on someone's MR: confirm the prior consent covers the final scope, have the user post the announcement approved at B, then push. **The user runs the push** from a ```bash block (`git -C <module> push <remote> HEAD:<branch>`; tooling.md "Author mechanics"); after "pushed", `git fetch` and confirm the remote head and, on a re-signed push, the signature status. Hand the user the MR link and draft for manual submission. Verify the target branch with them. Pipeline green **across the matrix**, reconciled with local runs (local `class.notFound` for optional deps means CI installs a require-dev we lack — not a code problem); then give the user the pipeline URL and result for their MR description. CI fixes stay inside scope.
- ⏸ **Checkpoint C.** Draft the statement as the last line of the issue comment (tooling.md "Statement"), then the hand-off (tooling.md "Posting") with `/do:label ~"state::needsReview"` as the label note. After "posted", fetch the note id and save `posted-<n>.md`.

## After

- `ai-contrib-log`: role `author-mr` (our MR) or `push-fix` (someone's MR), plus `design-comment` when a design note was posted.
- Maintainer rounds — **delta protocol**: diff since the last reviewed SHA, a checklist of their findings (addressed / partly / not), re-run the affected stage checks, respond with evidence, re-verify CI. Never self-RTBC.
