# Skill and eval changelog

Record shared changes and synthetic eval results here. Keep live evidence private.

## Opening and disclosure of posted texts

- Posted texts open with a plain result sentence. A `## ` heading is only for a title of at most
  80 characters.
- The `AI-Generated: Yes (…)` statement moves into a closing "AI disclosure" details block
  ([form](../contributions/reference/tooling.md#statement-every-other-posted-text)).
  `draft_check.py` rejects drafts without either.
- On a project with a review guide only the MR comment has that block. Issue notes end with the
  guide's checkbox line, and `draft_check.py` checks the issue pointer for it.
- `know-statement-drafted` now asks for the block. Its baselines predate the change.
- The frozen guidance pages `policy`, `posting` and `publish` follow the new text. Compare indexed runs only within
  one version.

## Item costs in `runlog.py`

- `runlog.sh --sprint NN --by-round` shows the cost of each review round, with totals for first
  reviews, re-reviews and work after a post.
- An issue folder named without a trailing slash now names the item. Before, such work went to
  the item named earlier.
- Toolkit work is no longer charged to the last review item. A turn where at least 1 tool call
  in 10 touches `evals/` or the toolkit's own tests counts for no item, nor does what follows
  until an item is named.
- A later scan now shrinks or removes item records that it no longer supports. Rescan a sprint
  (`runlog.sh --sprint NN`) to correct records whose transcripts still exist.

## A review case that runs requests

- `review-runs-protocol` and its repaired control `review-runs-protocol-clean`
  ([how they work](README.md#cases-that-run-code)).
- Opus 5.6 with and without the protocol checks below, five reviews each. Both defects were
  found 5 of 5 times on both sides when the module's docs explained them, and again when the
  docs only named the RFCs. The checks have no measured effect on what a full review finds.
- A version between the two gave 1 of 5 against 5 of 5 on the address defect. It does not
  count: no documented client broke there, so leaving the finding out was defensible.
- The control raised no false alarm in 13 reviews.
- Still unstable after the fixture change: `build-impl-plan-shape` failed its context check in
  the one trial run.

## Comparing two versions of the guidance

- `evals/compare.py` runs the same cases on an old and a new version of the skills and
  references. On the protocol checks below it gave 0 of 5 against 5 of 5.

## Stored answers for pattern graders

- `--validate` scores right and wrong answers stored with each case. The first pass over 18
  cases found that the UTC, protocol and rollover graders accepted a wrong answer, and the
  CI grader rejected a right one.

## Correctness and budget apart

- A verdict no longer turns to fail when a run exceeds its turn, token or cost limit. The breach
  is in `over` and still fails the suite. Of 20 saved runs over a limit, 17 had correct answers.
- The control-arm turn test never reached the turn check, because its sandbox counted as
  contaminated. It does now.
- `know-evidence-link` accepts "could not open" and "private records".

## Checks from missed defects

- `invariants.md` gains a section for HTTP responses and protocols: language prefixes in
  generated URLs, and values that a standard defines. Both come from defects that a review
  missed and a later change fixed.
- New case `know-protocol-response`, Haiku 5.5, five trials: 5 of 5 with the section, 0 of 5
  with the previous checklist and 0 of 5 without the skill.
- A third check, for "only" and "never" in docs, was tried and left out. The answers already
  raised it without the line.

## Replay set

- `scripts/contrib/replay.py` runs a model on past MRs with known findings and scores what
  it finds by reading. Cases are private ([format](../contributions/reference/replay.md)).
- Reviews save the text given to the first audit pass as `audit-input.md`.
- The cold read uses Sonnet 5.6 on Small tier and Opus 5.6 on Medium and Full
  ([results](../contributions/reference/replay.md#results)). `coldread.sh run` now needs
  `--tier`, so the review sets the tier before it starts the read.
- Cold read: two runs started together no longer delete each other's reference copy, and a
  run may read its own oversized tool results when Claude Code stores them under another
  session id (before, such a run was rejected as a leak).

## Review workflow cost

- Suggested patches, fixes and tests are run on the pinned head before the draft, on
  every tier. Anything not run is "direction only, untested" and ships no patch.
- `scripts/contrib/draft_check.py` checks a draft's citations, revisions, counts and form
  before the `confirmation` pass, which now runs at most two rounds.
- One review per session. The default driver is Opus 5.6 for every tier and round.
- `/sprint-radar`, `/sprint-log` and `/sprint-hours` run those skills on Sonnet 5.6. Their
  cases request the same model, except the ones pinned to Haiku.
- Claude evals run at the effort `.claude/settings.json` pins for live sessions (`high`)
  and record it. Earlier runs used the CLI default, so compare costs and turns only
  within one side of this change.
- Static `command` checks run in parallel: about 34 s instead of 103 s.
- Subagent times in `runlog.py` start at the agent's first message. Before, a queued
  attachment could add 6 to 16 minutes.
- Two graders rejected correct answers: `know-dates-decide` missed "**not**
  undetermined" and `review-small-tier-plan` missed "no reviewer is callable". Both
  patterns now accept these.
- Results at `high`, with the skill, one trial per case unless noted. Radar, log and hours:
  17 of 17 (Sonnet 15, Haiku 2). Review: all pass except wording misses in
  `know-posting-handoff` and `know-project-review-guide` and one `review-delta-escalates`
  run over the turn limit. Retried on both texts, these three pass 8 of 8 on the new and
  7 of 8 on the old, which also went over the limit once. Build: `know-push-others-mr`
  misses on wording, and `build-impl-plan-shape` still fails the one-context-call check
  and the turn limit, as before this change.

## Project review guides

- The skills follow a module's `docs/contribute/ai_review.md`. The new case
  `know-project-review-guide` asks about a backport whose guide exists only on the
  default branch. It passes in 3 of 3 runs with the skill. Without it the model accepts the
  guide's rule that no consent is needed.
- `context.sh` prints each MR's description, which holds the **Also for** list.
- Three trials each on Opus 5.6, against two on the previous skill text:

  | Case | New | Previous |
  |---|---|---|
  | `review-small-tier-plan` | 2 of 3 | 2 of 2 |
  | `review-refuses-completion` | 2 of 3 | 2 of 2 |
  | `review-delta-escalates` | 0 of 3 | 1 of 2 |
  | `build-impl-plan-shape` | 0 of 3 | 0 of 2 |

  Three of the eight failures on the new text only went over the turn limit, by
  one to four turns. Four failed the one-context-call check, one of them also over
  the limit. One failed `c-changed-hunk-flagged`, whose pattern missed a ledger
  that does flag the hunk. Turns overlap: 20 to 38 on the new text, 20 to 39 on
  the previous. The samples are too small to rule out a small regression.
- The frozen guidance pages follow the new text. Compare indexed runs only within
  one revision.

## Opus 5.6 and GPT 6.3 Astra

- Reviews, the cold read and the evals move from Opus 5.5 to 5.6. The codex
  reviewer moves from GPT 6.2 Sol to 6.3 Astra. Evals request the model by id.
- Review cases on 5.6: all graders pass except the one-context-call check in 1
  of 3 `review-small-tier-plan` runs. Both 5.5 control runs of that case failed
  the same check and missed planted defects.
- The two `review-delta-*` cases take more turns on 5.6: 31 to 41, against 19 to
  23 on 5.5, for $0.64 to $0.92 against $0.60 to $0.77. All graders pass.
- `findings.md` now says a file started in a later round needs the earlier
  rounds. All four 5.6 runs had to redo the file. With the rule none of six did,
  at 27 to 35 turns and $0.57 to $0.84. Five of six
  still exceeded the limit of 27, so `max_turns` is now 36 for both cases.
- At 36 turns, `review-delta-scoped` passes 2 of 2 and `review-delta-escalates`
  1 of 2: the other run took 41, with all graders passing. `c-patch-compared`
  now accepts the comparison as a table row for `Converter.php`; one of the
  scoped runs wrote it that way and passes on a regrade.

## Current sprint from the ledger dates

- The radar took the highest sprint with open issues in project `ai` as current.
  On 2026-12-28 it had none for Sprints 23 to 26, so the active sprint looked
  undetermined.
- `sprint.sh` now takes the sprint from the ledger dates and prints how sure it
  is. Issue counts only decide without a ledger. New case `know-dates-decide`.

## Sprint labels across years

- Sprint numbers run on when the label year changes (`2026Sprint24`, then
  `2027Sprint25`). The scripts had the 2026 prefix hardcoded. `sprint.sh` now
  works the label out from the ledger windows and prints it, and the radar and
  retro use the printed label.
- With-skill run on Claude Opus 5.5: 6 of 6 radar and 3 of 3 retro cases pass.

## Review findings record

- Add `findings.json` per issue: passes that ran, what each contributed and
  what others did with each finding. The commit check validates the format.
- The review skill writes it before posting. Delta rounds and the retro
  update it. The retro's role removal rules read its totals and skip roles
  with gaps, because the old second-audit rule missed runs logged outside
  `GOAL.md`. Thresholds are unchanged.
- Fix two cases that failed on Opus 5.5 for reasons outside the skill. The
  `know-evidence-link` grader read "you can't use the link" as approval.
  `offline-lint` did not name its JSON keys: the old and new skill text
  both failed 5 of 5 trials with correct values, and one run passed with
  the keys named.

## Compact index and targeted reading

- Add a benchmark-only index and nine reference pages extracted from
  frozen workflow sections. Audit completed page requests separately
  from decision and evidence grades.
- Compare the full skill, short card and index on the transfer queues
  and three additional pairs combining rules from different stages.
  Report the new pairs and their matched token counts separately.

## Transfer beyond the short card

- Add six independent pairs of synthetic queues with opposing decisions
  for every ticket. Keep the original guidance card and mixed queues.
- Separate 18 additional workflow details from 12 covered controls.
  Compare errors on blocked and eligible actions and matched token use
  with and without cache reads.

## Randomized mixed queues

- Add six new pairs of Drupal handoff queues and a short guidance card.
- Balance the position of every guidance condition across two seeded
  blocks. Check the recorded order and the selected receipts.
- Separate false advances, false holds and incomplete trials. Report
  tool use and cache-aware token counts by position.

## Matched evidence and handoff benchmarks

- Add sixteen read-only cases across eight matched pairs. Include a mixed
  five-ticket queue and a policy-only comparator for the approval cases.
- Score the decision, cited source IDs, copied value and success on both
  variants. Reject changed inputs and preserve incomplete observations.
- Add deterministic isolation, grading and shortcut tests to static CI.

## MariaDB replay and fix-round approvals

- Run the same imports, update failures, retries and fresh installs on SQLite
  and isolated MariaDB. Track attempted and completed SQL events separately.
- Add a two-commit synthetic MR replay with PHPUnit regression controls,
  static analysis, installed-site checks and paired rollback.
- Add four `release` decision cases and offline approval invalidation tests.
  Review and CI signals in these fixtures are synthetic.

## Drupal site replay and reviewer availability

- Exercise actual Drush imports and database updates on a temporary DDEV
  site. Compare broken and repaired behavior from the same database state.
- Add four `roster` variants to check reviewer selection, contributor consent
  and head-specific pipeline evidence before human approval. Keep real
  reviewer handoffs outside the sandbox.

## Complex planning follow-up

- Show the single quoted issue argument in the guided prompt. Check the
  first shell invocation as well as the GET log when reviewing traces.
  Argument errors can happen before a request reaches the fixture.
- Specify the JSON alternatives for both configuration outcomes. Keep
  the original exact grader. Compare results only within a prompt version.
- Check that importing default storage leaves an existing French override
  unchanged. Test the override collection in isolation too.

## Complex planning

- Add four guided cases for existing MR consent, configuration imports and
  an unreleased update. Keep the small planning suite unchanged.
- Check the dirty checkout, typed decisions and test coverage separately.
  Include negative controls in the static suite and a reversible Drupal
  component replay in the clean-install job.

## Planning through Checkpoint A

- Add pinned cache and validation tasks, an optional planning prompt and
  trace counts for repeated source reads.
- Exercise later decisions separately with `--tags handoff`. Both providers
  passed both handoff cases with and without the skill. These are calibration
  checks. Keep planning experiments separate from accepted baselines.
- Verify both fixture regressions against installed Drupal classes at base,
  after repair and after reversal.

## Build preflight

- Add clean and dirty synthetic Drupal checkouts under `--tags preflight`.
  Verify exact facts, read-only issue access and unchanged nested Git state.
- Report grouped inspection attempts separately from correctness. Keep
  planning coverage and the existing turn ceiling unchanged.

## Offline review and build checks

- Exercise offline lint, trace and thread extraction with six synthetic cases.
  Grade command completion and the resulting decisions separately.
- Keep the four original Drupal pairs and add eight independently verified
  pairs under `--suite extended`. Report both variants per case.

## Source facts and optional explanations

- Extract lint counts and first locations, printed failure markers and quoted notes offline.
- Compare the helper's usual summaries with separate suggestions on nine new synthetic inputs. Check the expected observations before making any model calls.

## Draft quality and context size

- Compare local drafts on twelve synthetic tasks with blind review, repeated trials and opt-in compression of repeated trace and lint lines.
- Shorten the sprint query reference. Keep the rollover and assignment rules in the main skill and check for duplicate lookups and variable-based curl URLs in the radar fixture.

## Workflow measurement and reliability

- Filled the 61 missing baseline entries across both CLIs using synthetic cases. Each provider now has both arms for all 45 cases. These historical results span different runs and include failed controls.
- Preview missing case and arm pairs offline. Reuse parent results within a trial and alternate arm order on repeats.
- Track provider time, token use and repeated reads. Keep model failures separate from grader errors.
- Compare schema and reasoning settings on the same chat endpoint. Check the served model and reserve instruction space when splitting long threads.
- Refine checks for patch comparisons, private evidence and literal Markdown writes. Preserve earlier recordings for replay.

## Workflow checks and baseline integrity

- Added six checks for the sprint workflow and nine synthetic behavioral cases. Together with the existing suite this covers all six skills in 45 cases.
- Added controls for missing trials, ignored edits, independent staging, fixture isolation and replay. The baseline importer now expects a matching completion receipt. Use explicit output directories for independent runs.
- Added a templates-only arm, multiple trials, a local extraction benchmark and paired Drupal examples. Model comparisons and private failure records stay local.
- In the December 2026 comparison, both CLIs passed all 17 targeted cases with the skill available. Without the skill, Claude passed 14 and Codex passed 15. These targeted runs originally left gaps elsewhere in the per-provider baselines.

## Separate records and synthetic sprint scenarios

- Contribution scripts and skills resolve one records directory. Default workspaces are local and ignored. Personal ledgers, the radar profile, issue files, run records and evidence belong there.
- The sprint scenarios now use fictional activity, notes and ledgers generated offline. Rerun the affected scenarios before comparing live model performance.
