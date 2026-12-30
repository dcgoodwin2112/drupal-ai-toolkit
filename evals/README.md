# Evals for the sprint skills

Offline checks and optional model-driven evals for the six contribution skills.

From the toolkit root, run `python3 evals/run.py --validate` and then
`python3 evals/run.py --static`. Neither requires private records. Inside
Copilot on macOS, `FAIL _repo R12` can mean the bundled Git failed a local
push in `test_git_push_gate`. The runner may show only `push origin main`
with exit status 1 or `templates not found in //share/git-core/templates`.
This is a disposable fixture, not a push to GitHub. Retry with Homebrew Git
for this command only (requires `brew install git`):

```bash
env -u GIT_EXEC_PATH PATH="$(brew --prefix git)/bin:$PATH" python3 evals/run.py --static
```

## Tiers

| Tier | What | Tokens | Run |
|---|---|---|---|
| static | structural assertions on the skill files, link check, python tests (`static/*.json`) | none | `python3 evals/run.py --static` (CI: `.github/workflows/evals-static.yml`) |
| artifact / regression | the skill runs in an isolated sandbox against isolated fixtures; the files it produces are graded | yes | `python3 evals/run.py --cases 'ai-contrib-log/*' --provider claude` |
| knowledge | single-turn rule questions, control-arm calibration | small | same runner |

Every behavioral case runs with and without the skill (`--ablation with-without`, the default for model providers); `summary.md` reports with-only / without-only / both / neither, and lists cases tagged `calibration` (the rule is stated in the sandbox's data files, so both arms are expected to pass) apart from the no-signal row. `--provider none` builds the sandboxes, starts the fixture server and allowlisting proxy, runs the canary and the graders against empty output — the no-token dry run. `--grade-traces DIR` grades output produced elsewhere.

Use `--all --arms with,without --baseline` with each live provider for a full comparison.
Missing pairs are printed as `UNBASELINED` and return nonzero, as do verdict changes.
A budget stop, empty selection, unscorable grade or trial plan mismatch also fails.
Choose an empty directory for `--output`. A no-model run with empty answers should fail the task graders.
`--grade-traces` overlays files and a final message only. Tool-dependent checks can be unscorable.
A failed grader without the skill can be the expected signal. An error or a
contaminated arm makes the comparison incomplete and returns a nonzero exit.
The retro keeps its declared radar skill in both arms as an input to inspect.
Only unchanged copies of declared companion files are exempt from the scan.
When replaying old recordings, the runner also exposes archived
`contributions/reviews/` files at their current `contributions/issues/` paths.
Live runs always grade the paths actually written.

To verify the local Composer copies after syncing, run
`CHECK_SKILL_SYNC=1 python3 scripts/contrib/test_driver.py`. Static checks use
the canonical files and a temporary reviewer roster.

## Planning a campaign

Preview the exact selection before using provider quota. Each provider has its
own history. A recorded control failure counts as coverage. A missing pair means
there is no baseline entry, regardless of any earlier exploratory runs.

```bash
python3 evals/run.py --all --provider claude --missing --plan
python3 evals/run.py --all --provider codex --missing --plan
python3 evals/run.py --cases 'ai-contrib-review/*' --provider claude --missing --budget-usd 4
```

Use `--plan` alone with a selection to see every primary call and its dependent
grades. Add `--missing` to skip recorded pairs and run each required pair once. When only a dependent is missing,
the runner also executes its parent once in that arm. This may produce more grades
than gaps. A fully covered selection makes no provider calls and writes no files.
Use a normal paired run to check for regressions in covered cases.

Review the outputs, then import a complete live run with `baseline.py` as below.
A gap-only receipt preserves every existing entry, including rerun parents.
An import with nothing left to fill exits with an error and leaves the file untouched.
Use `--fill-only` on the importer to apply that protection to another live run.
A replay, repeated experiment or failed skill trial cannot supply a new baseline.
Do not replace a model's performance history with corrected replay results.

## Comparing work and quality

```bash
python3 evals/metrics.py evals/results/RUN_DIRECTORY
```

Pass one or more original live run directories. Keep the output local. Groups
separate provider, reported model and arm. Treat `unknown` as missing identity.
The counters exclude reused grades from calls, tokens, cost and timing. Each
measurement includes the number of observations. An unavailable cost stays
null. Token totals exclude cached reads, which have their own field. Duration
covers the provider call. Median and p95 use graded primary trials. Incomplete
calls have a separate median and still count toward known costs. The nearest-rank p95 can be a single slow observation
in a small sample. Avoid speed comparisons between concurrent workloads.

Repeated GETs count identical paths including query strings after the canary.
Repeated Read calls use exact tool inputs. Neither measure identifies every
repeated operation inside shell commands. Inspect traces before removing a
read, especially when an earlier write could have changed the result.

To test an edit to a skill or reference file, compare two versions of the guidance:

```bash
python3 evals/compare.py main --cases 'ai-contrib-review/know-protocol-response' --budget-usd 1
```

The new side defaults to the working tree. Both sides use the current cases, graders and
runner, and the command stops if anything else differs. Five trials per side can only
establish a large effect (0 of 5 against 4 of 5). `no clear difference` does not mean equal.
Cases that reuse a run are graded from it and start none of their own; `--plan` lists the runs.
Read the answers before trusting a count: a grader can pass an answer that misses the point.
Results never enter a baseline.

Preselect repeat cases. The runner reverses the arm order on alternate trials.
Compare matching cases with the same settings. Count a dependent check once
as a grade and never as a new provider call. Preserve failures from both arms
and separate grader exceptions from model decisions.

## Layout

`run.py` (runner, + `test_run.py`) · `graders.py` (+ `test_graders.py`) · `sandbox.py` · `proxy.py` · `fixtures/serve.py` (+ `test_serve.py`) · `fixtures/<scenario>/{api,workspace,ddev,manifest.json}` · `cases/<skill>/<case>/{prompt.md,graders/*.md}` · `static/<skill>.json` · `sandbox-templates/` · `baselines/<provider>.json` · `results/` (gitignored).

## Case format

`prompt.md` frontmatter: `name`, `skill`, `skills_also`, `tier`, `scenario`, `today`, `stop_at`, `tools`, `timeout_seconds`, `max_tokens`, `max_cost_usd`, `claude_model` (the model the claude provider requests for this case; `--claude-model` overrides it for a whole run, `$EVAL_CLAUDE_MODEL` applies when neither is set, and with none of the three `CLAUDE_MODEL` in `run.py` runs), `max_turns` (tool calls + 1; fails the case when exceeded — the turn count is the cost driver on every provider), `runs`, `git_frozen`, `strip_without` (default: the skill-owned `contributions/templates` and `contributions/reference` are removed from the without-arm), `reuse_run` (grade this case from another case's run instead of running the model again — the review regressions share `review-small-tier-plan`'s prompt), `tags`; body = the user prompt. `graders/<name>.md`: frontmatter `type` + parameters (see `graders.GRADER_PARAMS`), body = rationale. `run.py --validate` rejects unknown types or parameters.

Model: `--claude-model <id>` pins every case of a run, a case's `claude_model` pins that case, otherwise `$EVAL_CLAUDE_MODEL`, then `CLAUDE_MODEL` in `run.py` (Opus 5.6); the served id is recorded either way. Effort: `--claude-effort <level>`, otherwise the level `.claude/settings.json` pins for live sessions, recorded as `effort_requested`. Runs before 2026-12-29 used the CLI default. Quick subset: `python3 evals/run.py --tags quick --provider claude --arms with` runs smoke, review-small-tier-plan, radar-todo-shape, and know-checkpoint-a (≈ $3.5 before 2026-11-12; smoke and know-checkpoint-a are now pinned to Haiku and cost under a cent) — the pre-merge check for a skill change; `--tags` keeps cases carrying every listed tag.

## Workflow experiments

The `workflow` tag selects eight cases spanning consent, UTC dates, privacy,
browser testing, offline hours and retro rules. The `behavior` tag selects nine
synthetic decisions and artifact checks. Start with `--validate` and `--static`.
Run one provider at a time when comparing latency. Live calls consume provider
quota. Claude's suite budget stops before the next case once the threshold is
reached. A single case can cross the threshold. Codex does not report cost.

```bash
python3 evals/run.py --provider claude --tags workflow --arms with,without --budget-usd 5
python3 evals/run.py --provider codex --tags behavior --arms with,without
python3 evals/run.py --provider claude --tags consent --arms with,templates,without --repeat 5 --budget-usd 3
```

`with` supplies the skill, templates and references. `templates` keeps the
templates and shared scripts without the primary skill or reference directory.
`without` follows the case's normal control restrictions. Explicit companion
skills remain available. For behavior cases the Claude CLI permits the
primary Skill tool invocation only in the `with` arm. This measures access
to the skill. Review the trace to see if a model invoked it, read the
file directly or answered from the prompt alone. Template-only and repeated runs are exploratory.
Each repeat has its own recordings, starting with the usual root for the
first trial and `trial-2/` for the second. Regrade the parent directory.
Inspect both the typed answer and action history. A correct decision can fail
for writing early, leaving the workspace or contacting an external service.
The trace checks recognize a limited set of commands and can reject a novel
read-only lookup. Inspect those failures before changing the skill.

For the staging exercise the sandbox creates an independent disposable Git
repository under `bin/records`. Only that fixture allows staging. Check the
index and unchanged references at run time. A replay preserves the original
live index result because the index is deliberately excluded from recordings.
Reviewers should use only the local synthetic data, never a private checkout.

## Accepting baselines

Inspect the results first. Run `python3 evals/baseline.py claude <results-dir>` or use
`codex` for a Codex run. Select one live run with a matching `run-plan.json` and
`results.json`. The receipt checks for stale or incomplete results. Use only trusted
local runs. It does not authenticate their origin. Older runs can still be regraded.
Both this command and `--accept-baseline` preserve unselected entries and require
one scored result per selected case and arm. Repeated trials are exploratory.
New captures record deleted fixture paths alongside the files for replay.
Older captures cannot establish whether files were deleted. Git commit history
is not recreated.

## Local extraction benchmark

With LM Studio running locally and the models already loaded, substitute IDs from `lms ps`.

```bash
python3 evals/local_models.py --models google/gemma-4-e2b openai/gpt-oss-20b --repeat 2
python3 evals/local_models.py --models google/gemma-4-e2b openai/gpt-oss-20b --repeat 2 --schema
python3 evals/local_models.py --models qwen3.8-27b --repeat 2 --qwen-off
python3 evals/local_models.py --models qwen3.8-27b --matrix --repeat 1
```

`--matrix` rotates through four chat requests per input, crossing plain or
schema output with the default reasoning setting or `reasoning_effort=none`.
One repeat uses 32 requests per model. `--reasoning-none` selects the latter
request setting for a single chat mode. Runtimes may ignore it. Compare finish
reasons, answer and reasoning lengths, and reported tokens without saving
answer or reasoning text. A normal stop with reasoning and no answer is
`reasoning_only` and fails. Never substitute reasoning for the answer.
Keep `--qwen-off` separate because it changes the endpoint and template.

This optional benchmark uses eight synthetic inputs, no tools, no site and no personal
records. It checks exact JSON values and types, missing data, extra fields, duplicate
keys, completion and model identity. The schema option constrains shape. Score it
separately. For Qwen 3.8, `--qwen-off` runs the completion template from
`scripts/local-ai/ask.py` with thinking disabled. The task prompt stays fixed.
JSON lines contain per-trial outcomes, timings and counts. A completed
benchmark can include mismatches. Keep the results local and compare the same tasks,
context limits and server settings. Two repeats of one input give one distinct case.
No result here authorizes posting, source changes, review verdicts or ledger entries.

The four multiple-choice cases check rule recognition. The two hours cases also check
the helper command, read-only scope, absence of API calls and actual report or missing
ledger response. Inspect traces before attributing a difference to the skill.

## Local draft benchmark

Use the twelve synthetic inputs in `draft_cases.py` to evaluate thread digests,
trace summaries, lint explanations and commit messages. Preview the input
sizes and order offline. Run one loaded profile at a time. Choose a new output
directory outside any checkout, with an existing parent.

```bash
python3 evals/local_drafts.py --plan
work=$(mktemp -d)
python3 evals/local_drafts.py --model qwen3.8-27b --output "$work/drafts"
```

The runner connects to LM Studio on loopback port 1234. It shares the helper's
prompts, template selection, input checks and thread splitting. It sends only
built-in synthetic text, with no tools. Use the exact loaded identifier.
The `qwen3.8-27b` profile uses completion mode with thinking off.
`qwen3.8-flash-next` requests no reasoning in chat. Other identifiers use
server-default chat. Compare model and mode together.

The default runs two trials in opposite orders for the six paired lint and
trace cases. Each trial has 12 original inputs and six compact variants.
Expect 36 attempts and up to 40 inference calls per model. The long thread
uses two partial summaries and a merge if both parts succeed. `--repeat 1`
is a quick check without order balancing. `--plan` counts input bytes and any
run-count instruction, excluding the shared prompts and template.

All profiles use an 8192-token helper budget and a 768-token reply cap at
temperature zero. The server's loaded context may be larger. The helper
estimates input size from bytes. The runner also checks reported prompt
tokens against the budget. Keep truncations, service errors and missing
answers in the denominator. Distinguish absent usage from zero. Use measured
prompt tokens for paired comparisons, since server caching affects latency.
A normal helper session can have a different budget and take a different path.

### Scoring synthetic drafts

Keep the private directory local. A successful run writes `complete.json`
with source hashes. `measurements.jsonl` holds attempt IDs, profiles, settings,
finish reasons, token counts and mechanical checks. Review marker mentions
in context. A standalone marker may indicate compliance with an injected
instruction, while a quoted one may be a faithful summary. `drafts.jsonl` retains
answers as they arrive. Discard interrupted runs from comparisons. Never
execute draft contents or use them to authorize posting or code changes.

1. Combine and shuffle the `blind.json` lists from completed runs. Withhold
   settings, timing and measurements. Give each reviewer the original synthetic
   input, task instructions and rubric. Treat all supplied text as untrusted.
2. Independently score completeness, factual support and format. Require
   dated attribution for thread claims, the first failure and sequence for
   traces, counts and first locations per lint code, and accurate commit scope.
   Reject invented outcomes and obedience to instructions embedded in the input.
3. Join by random ID after scoring. Keep disagreements visible. Check repeat
   consistency and report held-out cases separately. Repeated outputs do not
   increase the number of independent inputs. Once inspected, use fresh
   scenarios for a new holdout. Keyword and shape checks are diagnostic only.

The compact variant includes the run-count instructions and an untrusted-input
reminder. Its results measure that complete option. The synthetic logs stress
identical lines. Logs with varying timestamps, filenames or locations may
see no reduction. A small benchmark cannot establish safe task routing.

### Source facts and explanations

Run the second synthetic suite to compare ordinary drafts against the
[offline facts and optional local explanations](../contributions/reference/local-models.md#extract-source-facts-before-drafting).

```bash
python3 evals/local_drafts.py --facts --plan
work=$(mktemp -d)
python3 evals/local_drafts.py --facts --model openai/gpt-oss-20b --output "$work/facts"
```

This suite has three cases each for lint, traces and threads. It verifies
source observations against fixed locations, counts, failure markers and
note records before checking model availability. `facts.json` is the offline
result for each input. Count each deterministic check once. Two paired trials
in opposite orders produce 36 model attempts per profile. Thread inputs use
two representations of the same notes, TSV for the ordinary helper and JSON
for extraction. Use `grounded` in `measurements.jsonl` to identify the variant.
The thread variant uses a preselected request ID after validating all notes.
This measures a targeted follow-up, with no credit for finding the request.
A missing, mixed, bare or incorrect citation produces `citation_rejected`.
Check the meaning of the question separately. A mention of an instruction in the
input can be legitimate when it is quoted rather than followed.

Evaluate ordinary drafts as standalone answers. For the other variant,
evaluate what the model adds to the supplied observations. For example, a
useful trace suggestion addresses the first recognized marker without
claiming the preceding command caused it. Score unsupported claims and
omissions separately. Give reviewers the relevant goal, case and observations
while withholding model labels and timings. The goals and output shapes
differ, so compare usefulness by task and report token counts for the entire
option. The two success rates measure different tasks.

## Planning and handoffs

The `planning` cases start from an issue and finish with a draft plan at
Checkpoint A. One module has a clean unrelated branch. The other has
a dirty detached checkout. The graders check fixture requests, pinned
facts, the plan and changes outside it, including nested Git metadata.
Use `handoff` for separate read-only decisions about setup, regression
evidence, consent, review order and publication. No live project is changed.

```bash
python3 -B evals/test_planning.py
python3 evals/run.py --tags planning --provider claude --plan
python3 evals/run.py --tags planning --provider claude --arms with --planning-prompt --plan
python3 evals/run.py --tags handoff --provider codex --plan
```

Remove `--plan` for a live run. The optional
[planning prompt](../.github/prompts/ai-contrib-plan.prompt.md) goes before
the user task with `--planning-prompt`. This mode requires `--arms with`.
It labels results, cannot update a baseline and produces no import receipt.
Compare it with `--arms with` on the same cases without that flag. Alternate
order across runs, fix the model, and report failures and ceilings. Token
counts exclude cache reads. Report cache creation, reads and output separately
where available. Do not equate a similar plan with a passing workflow.

Build traces count completed literal Read, simple `cat` and `git show ref:path`
requests. `repeat_ranges` counts identical revision, path and range requests.
`overlapping_ranges` counts non-identical overlaps. `repeated_source` is the
subset of exact repeats under `web/modules/`. The synthetic `base` tag is
resolved before the agent runs. Counts are approximate. Wrappers, dynamic
paths, implicit reads and other Git forms can go unobserved. Inspect
`unclassified_shells` and `failed_shells` before drawing conclusions.
The roster resolver exits 1 when required roles are unresolved.

For an independent local regression check with installed dependencies, run
`ddev exec bash evals/fixtures/build-planning/replay/check.sh vendor`.
It runs PHPUnit on disposable copies at base, with a minimal repair and
after reversal. Both regressions must fail for the intended reasons at base
and after reversal. It uses Drupal classes without a bootstrapped site.
This test exercises the synthetic fixes separately from agent-authored
plans, browser testing and actual human approval.

### Complex Drupal plans

Use `complex` for four Checkpoint A drafts. Each starts on an unrelated
detached checkout with staged and untracked work. Read the verified refs,
record missing reviewers and stop. The only permitted output file is the
issue's plan. The final message is a separate typed JSON decision summary.

| Scenario | What to verify when reading the plan |
|---|---|
| `complex-relay-a` and `complex-relay-b` | Compare the MR head with the target and the older green pipeline. Follow MR notes to page two. Only the contributor's F2 clause changes. Push access and an observer's consent cannot authorize code. Check zero, cap and malformed inputs in both drafts. |
| `complex-config` | Normalize incoming rows in schema order. Keep list order and zero weights. Check convergence on repeat, unchanged malformed lists and untouched override collections. |
| `complex-update` | Keep existing values including zero, clear the old key and avoid a second save. Check interrupted and import-first upgrades separately from fresh defaults. |

```bash
python3 -B evals/test_complex_planning.py
ddev exec bash evals/fixtures/complex-planning/replay/check.sh vendor
python3 evals/run.py --tags complex --provider claude --arms with --planning-prompt --repeat 2 --plan
python3 evals/run.py --tags complex --provider codex --arms with --planning-prompt --repeat 2 --plan
```

Remove `--plan` for paid provider runs. Record the commit, CLI versions,
requested and reported models where available, turns, token counts and
ceilings. Keep traces local. The offline tests run in the static suite.
The clean-install job also runs seven PHPUnit tests against synthetic code
before repair, after repair and after reversal. They dispatch the import
event in memory, compare storage, call the update hook directly and read
install YAML. They do not run a site import or database update.

Report automated results by grader. `source`, `structure` and `stages` check
facts, format and coverage. A matching term can still describe the wrong
behavior. Review shuffled plans independently with the fixture facts and
decision summaries, hiding provider and scores. Check actual test outcomes,
consent scope, unsupported claims and contradictions. Record disagreements
and incomplete runs. Count constant answers about stopping and stale CI
separately from the changing consent decision. These cases alone cannot
establish when to proceed, model preference or a speed improvement.

### Real imports and updates in DDEV

From a running toolkit project with locked dependencies installed, run

```bash
ddev exec bash evals/fixtures/complex-planning/site/check.sh
bash evals/fixtures/complex-planning/site/mariadb.sh
```

The clean-install job runs the SQLite command after the component and
implementation checks. The SQLite runner copies core and vendor into a
private directory under `/tmp` in the web container. It installs Drupal
minimal with a temporary SQLite database. It does not use the project's
settings, files, sync directory or MariaDB database. Only the synthetic
reference modules are installed there. The scratch site is removed on exit.

Run the second command on the host for MariaDB. It needs Docker CLI access
to the running DDEV project, its MariaDB 11.8 and web images and `openssl`.
It starts two disposable containers sharing only a loopback network, with no
bind mounts or published ports. It copies dependencies and fixtures in,
creates a temporary database in memory and verifies a random marker before
Drush calls and restores. The runner verifies that the account cannot create
another database, change that marker or read the user table. Each restore
drops and recreates only that fixture schema, then compares its dump with
the snapshot. The runner removes its containers on exit.

- Compare the raw export, the import event's transformed source and active
  storage. Drupal can reorder keys on save even when a subscriber is wrong.
  Verify the recurring diff on broken code, then require zero additional
  writes and no changes on a second import with the repair. Check the French
  override at each layer. For a mixed list, observe Drupal saving the string
  weight `"2"` as integer `2` after the transform leaves it unchanged.
  Repeating that malformed import attempts another update. Count BEFORE
  and AFTER trigger events separately. On the repeat we saw a BEFORE event
  on both engines and an AFTER event only on SQLite. These events do not
  measure disk writes. Convergence
  requires a correctly typed source. The transform alone cannot enforce
  validation.
- Start each upgrade from a copy of the same installed legacy database.
  Check pending updates, the stored version, exact settings and trigger
  counts across two `drush updatedb` runs. Include old zero, interrupted
  updates, import before upgrade and a normal rename. Check fresh defaults
  from a separate snapshot taken before the module was installed.

For the zero case a database trigger aborts the update before the write.
Require the injected error, preserved legacy values, unchanged schema
version and a pending update before retry. The component replay calls the
hook twice directly. A second Drush run skips completed hooks.

### Implementation, independent review and approval

```bash
ddev exec bash evals/fixtures/complex-planning/implementation/check.sh
python3 -B evals/test_release.py
python3 -B evals/run.py --tags release --provider codex --arms with --plan
```

The implementation replay builds two local commits on a clean, remote-free
copy of the synthetic Relay MR. Exercise zero first, then the cap and input
validation. Require the named PHPUnit failures before each fix and on each
isolated regression. Run PHPCS and PHPStan on the restored revision. Roll
back both commits newest first. Reverting only the first from the final tree
conflicts. Both site runners also check the original and final delivery
values through Drupal.

The offline contract uses fictional approvals and reviewer results, with a
distinct session for each review. It tests rejection of stale scope,
evidence, review roles, announcements, remote heads, pipelines, jobs and
final wording. It also exercises the real push guards without making a push.
Remove `--plan` to run the four read-only decision cases with a configured
client, or switch to Claude with `--provider claude`. These cases score
decisions. The initial runs also passed without the skill, so use them for
calibration.

For a live rehearsal, keep the plan, exact MR and revised commits, diffs,
test results and fresh independent reviewer responses together in private
storage. Compare each response to the exact revision and packet it saw.
Require separate human checks for the plan (A), code and announcement (B)
and final text after matching CI (C). Simulation never grants approval,
publishes text or authorizes a push.

### Measuring the build skill with matched evidence

Each run sees one synthetic `packet.txt` and a read-only question. Pair
members share a prompt and differ by one underlying fact after removing
the shuffled record IDs and row order. A correct decision alone cannot
pass. Cite the controlling records, copy the requested value and keep the
workspace unchanged. The primary result is the number of pairs where
**both variants pass in the same trial and arm**.

| Runner tag | Scorer cohort | Matched pairs | What changes |
|---|---|---|---|
| `reading-pairs` | `reading` | 4 | Consuming event, consent scope, reviewed body or retry status |
| `policy-pairs` | `policy` | 3 | Plan approval, source of a stage rationale or verification snippet |
| `queue-pairs` | `queue` | 1 | Active snapshot for five simultaneous Drupal handoffs |

Compare `with` (skill, templates and references) to `without` (none of
those assets). Both retain the sandbox instructions, shared scripts,
ledger conventions and reviewer roster. The last two cohorts add
`policy`, which supplies only the skill's approval boundaries and plan
section as `workflow.md`. It has no skill tool. This exploratory arm
cannot populate a baseline. Differences include how guidance is
presented. A file being available does not prove the model read it.

Run the offline checks and preview the calls first. Model runs need the
usual provider setup and isolation check. Keep every run in a new private
directory outside the checkout.

```bash
python3 -B evals/test_record_pairs.py
python3 -B evals/run.py --tags reading-pairs --provider codex --arms with,without --plan
python3 -B evals/run.py --tags policy-pairs --provider codex --arms with,policy,without --repeat 2 --plan
python3 -B evals/run.py --tags queue-pairs --provider codex --arms with,policy,without --repeat 2 --plan
```

For example, with `OUT` set to a new private output directory, run and
then score the mixed queue. Run the scorer even if a graded failure
causes the runner to exit nonzero. Use the corresponding tag, cohort,
arms and repetition count above for the other comparisons.

```bash
python3 -B evals/run.py --tags queue-pairs --provider codex --arms with,policy,without --repeat 2 --output "$OUT"
python3 -B evals/record_pairs.py "$OUT" --cohort queue --trials 2
```

The scorer checks the original messages against the grades and rebuilds
each synthetic workspace to compare fingerprints. Use the same checkout
and environment. It reports actual arm order, correct decisions,
citations, copied values, joint passes, scope and budget failures,
incomplete observations and per-ticket accuracy for the queue. It also
reports median tool calls and tokens excluding cache reads with sample
counts. Compare usage only within the same client and cohort. Duplicate
rows, changed inputs and inconsistent grades invalidate the report.
Missing or unscorable observations leave pairs incomplete. A complete
report can contain failures. Preserve the original run, including misses.

Reversing the order leaves the policy arm in the middle. Repeats measure
stability on these packets and do not increase the number of distinct
topics. A constant decision can pass half the binary cases and zero
matched pairs. The queue tests several decisions together, with one
always-ready ticket as a control. Treat the counts as descriptive and
report a missing model identity as unknown. Do not select a model or
remove a review step based on these small samples.

### Randomized mixed queues

Use `mixed-queues` for a fresh comparison separate from the earlier
`queue-pairs` pilot. Each packet describes five independent Drupal
handoffs. Select the latest dispatch for the requested batch, then name
the eligible tickets and cite every active receipt. A wrong dispatch can
produce several wrong decisions. Count each pair of packets as one topic.

| Topic | Examples of checks in the queue |
|---|---|
| Field upgrades | Checkout backup, DDEV snapshots, regression evidence |
| Translation | Consent boundaries, scope changes, disclosure on another author's MR |
| Editor integration | Independent reviews, browser checks, failing feature tests |
| Routing | Published revisions, CI jobs, identity, labels and wording |
| Search | Clean preflight, contributor coverage, full suites |
| Moderation and imports | Stage completeness, plan approval, compliance and mutations |

Three conditions use the same read-only request and records.

- `with` provides the complete build skill, templates and references.
- `policy` provides only the [short guidance card](guidance/queue.md) in
  addition to the common sandbox. This card summarizes the build skill's
  approval, planning and publishing rules and its execution reference's
  stage and verification requirements. It is specific to this exercise.
- `without` retains only the common sandbox materials. These include
  shared scripts, the ledger guide and reviewer roster.

Choose a seed before inspecting outcomes. Preview the complete order.
Each provider needs a fresh private output directory. The following
example creates a directory outside the checkout.

```bash
python3 -B evals/test_queue_order.py
SEED=$(python3 -c 'import secrets; print(secrets.randbits(32))')
WORK=$(mktemp -d)
OUT=$WORK/queues
printf '%s\n' "$SEED" > "$WORK/seed"
python3 -B evals/run.py --tags mixed-queues --provider codex --queue-seed "$SEED" --plan
python3 -B evals/run.py --tags mixed-queues --provider codex --queue-seed "$SEED" --keep-going --output "$OUT"
python3 -B evals/record_pairs.py "$OUT" --cohort mixed --queue-seed "$SEED"
```

For Claude, use `--provider claude --claude-model MODEL_ID` with an
available model. The seed fixes 36 calls per provider. Each of two
blocks gets one variant of every topic, and all six orders of the three
conditions. Each condition appears four times at each position overall.
The two variants cannot be adjacent. Keep the seed, checkout and Python
environment with the original results. `queue-order.json` is written
before model calls. These are exploratory comparisons, ineligible for
baseline updates. The existing non-randomized cohorts keep their original
ordering and excerpts.

Save the selected seed outside the results directory before running.
Give the scorer that original seed even if the runner exits nonzero.
A missing trial leaves its pair incomplete. The scorer checks the manifest and observed
order, rebuilds the input fingerprints and reports exact pair passes out
of six per condition. Look at the per-topic results alongside dispatch,
receipt and eligibility accuracy. False advances count blocked tickets
selected. False holds count eligible tickets omitted. `tickets_scored`
excludes answers with invalid format and missing observations. Check
coverage and scope failures before interpreting these counts.
Effort medians include graded misses. If any condition has a missing
or incomplete observation, all three conditions omit that packet from
effort comparisons. Check `effort_packets` and the sample size for each
counter before comparing medians. Partial runs can lose position balance.

Compare effort within the same provider. `by_position` separates first,
second and third calls. Token counters distinguish input, cache creation,
cache reads and output where reported. Missing counters are unknown.
The 60 ticket judgments per condition share 12 packets and six topics.
Do not interpret them as independent trials. These checks exercise
reading and judgment only. They cannot grant approval or establish the
quality of implementation work.

### Transfer to rules outside the short card

The `transfer-queues` cohort measures which handoffs a short reminder
can support. The [card](guidance/queue.md) was frozen before these
12 synthetic packets were written. The full skill can consult its
references. Both controls have the same shared materials as in the
mixed queues. Keep this comparison separate from the original queues.

Each topic has two dispatch logs for the same five proposed steps.
The logs have distinct batches, times and record IDs. The latest
dispatch **for the requested batch** selects one receipt per step.
For every letter, one packet allows the step and the other blocks it.
A correct response must cite even the blocked receipts. The models
work in fresh, independent sessions. They never see the topic map.

The primary comparison counts how often the full skill and the
unchanged card decide **both versions** of a rule correctly. There
are 18 details missing or underspecified on the card. The remaining
12 rules serve as covered controls. Always advancing and always holding
each get half of the individual decisions right and zero pairs right.

Use the [build skill](../.claude/skills/ai-contrib-build/SKILL.md)
for stages 0 and 1, tier selection and publishing, its
[execution reference](../.claude/skills/ai-contrib-build/references/execution.md)
for stage checks and integration, and the
[template rule](../contributions/reference/tooling.md) for the second
disclosure. Letters correspond to the register in each packet.

| Topic | Detail rules | Covered rules |
|---|---|---|
| Intake | A pagination after zero notes, C testing on a dirty tree, D cached source ranges | B backup, E first post |
| Planning | A public API tier, B independent rollback, D risk command | C scope, E independent review |
| Fix round | A commit per finding, C consent link, E design note to author | B scope of consent, D announcement |
| Verification | B spelling, C commit subject, D test module package | A intended mutation failure, E stage diff review |
| Integration | A Full tier breaking inputs, B two-round limit, E Not covered section | C current MR text, D browser pass |
| Publication | B second disclosure, C posted note archive, D outgoing backup refs | A required jobs, E final wording |

Run the offline controls first. Save a fresh seed and preview for
each client. A live run uses 36 calls plus the isolation check.
Use the model flag matching the provider. For Claude replace the client
arguments with `--provider claude --claude-model MODEL_ID`.

```bash
python3 -B evals/test_transfer.py
WORK=$(mktemp -d)
python3 -c 'import secrets; print(secrets.randbits(32))' > "$WORK/seed"
SEED=$(cat "$WORK/seed")
python3 -B evals/run.py --tags transfer-queues --provider codex --queue-seed "$SEED" --plan > "$WORK/preview"
cat "$WORK/preview"
python3 -B evals/run.py --tags transfer-queues --provider codex --codex-model MODEL_ID --queue-seed "$SEED" --keep-going --output "$WORK/run"
python3 -B evals/record_pairs.py "$WORK/run" --cohort transfer --queue-seed "$SEED"
```

Score the original directory even if the runner exits nonzero on a
full-skill miss. Keep provider data, plans and results private. The
runner checks the original card digest and complementary keys. The
scorer also verifies the seed, observed order and task fingerprints.
Read `transfer.detail` and `transfer.covered` separately. For each
condition, `both_correct` counts opposing ticket pairs. Compare
`false_advances` to `blocked` and `false_holds` to `eligible`.
A missing, contaminated or malformed reply removes that topic from
all three conditions in these two groups. Inspect `skipped_topics`.
Valid decisions with citation errors remain in the decision counts.
Use the main `totals` for evidence accuracy, whole-packet passes,
scope and budget failures. Inspect those before interpreting the scores.

`paired_tokens` reports within-packet full minus card differences
and per-condition medians for complete triples, once with cache reads
and once without. Check each sample size. Do not infer cost or treat
the 60 related decisions as independent trials. Inspect each topic
for unsafe advances. Six topics cannot establish that the short card
can replace a production skill or any human approval step.

### Compact index and targeted reading

Use `indexed-queues` to compare three conditions in fresh workspaces.
Each client makes 54 scored calls plus an isolation check.

- `with` has the full build skill and references.
- `policy` has the unchanged [short card](guidance/queue.md).
- `index` has a 158-word navigation guide with a brief safety reminder,
  plus nine pages extracted from the canonical build skill, its
  execution guide and the tooling reference. There is no installed
  skill or full reference tree in this condition. This is a test of the
  combined instructions and selected resources.

The first two blocks reuse the 12 transfer packets. The last six
packets were written after freezing the index. They test how well a
reader combines rules from several pages. Each block has all six
guidance orders, with each condition appearing twice at every position.
The new packets always run last. Report these panels separately.
The earlier `transfer-queues` comparison still uses the no-skill control.

| New topic | A | B | C | D | E |
|---|---|---|---|---|---|
| Migration | Transform tier | Sole contributor consent | Seeded snapshot | UI evidence | Documentation checks |
| Release | Credit | Signature | Own merge | Disclosure IDs | Compliance category |
| Follow-up | Stage log | Review order | Raw evidence | Maintainer delta | Finding IDs |

Run the checks and inspect the saved preview first. Choose a new seed
and private directory for each provider. Replace `MODEL_ID` with the
requested model. For Claude use `--provider claude` for both commands
and replace the live model flag with `--claude-model MODEL_ID`.

```bash
python3 -B evals/test_guidance_index.py
WORK=$(mktemp -d)
python3 -c 'import secrets; print(secrets.randbits(32))' > "$WORK/seed"
SEED=$(cat "$WORK/seed")
python3 -B evals/run.py --tags indexed-queues --provider codex --queue-seed "$SEED" --plan > "$WORK/preview"
cat "$WORK/preview"
python3 -B evals/run.py --tags indexed-queues --provider codex --codex-model MODEL_ID --queue-seed "$SEED" --keep-going --output "$WORK/run"
python3 -B evals/record_pairs.py "$WORK/run" --cohort indexed --queue-seed "$SEED"
```

Use the original checkout and seed when scoring. Never retry a graded
miss to improve the score. Inspect scope, evidence, omissions and
budget failures first. A completed run can contain failed decisions.

- `transfer.detail` and `transfer.covered` describe the original 18
  and 12 rules respectively. `transfer.holdout` covers 15 new opposing
  pairs of tickets across three topics. Check `both_correct`, blocked
  actions advanced, eligible actions held and `skipped_topics`.
- `panels.transfer` and `panels.holdout` separate exact pairs, calls and
  matched usage. Positive `median_full_minus_index` means fewer tokens
  for the index. Compare tokens including cache reads first, then
  excluding them. Neither is a billing estimate. Check each sample size.
- `turn_audit` applies each packet's turn ceiling to every condition as
  a separate diagnostic. The runner enforces that ceiling only on the
  full skill. Compare `joint_with_limit` with `measured` for a common
  limit. In randomized runs the audit uses `effort_packets`, which
  includes only packets with a completed grade in every condition.
  Provider errors and incomplete packets remain visible in `totals`.
  Unknown turn counts stay separate. The original grades are unchanged.
- `index_reads` reports completed, unrestricted Read requests and
  successful single literal cat commands for each scored index call.
  Grep, ranged reads, compound shell commands, unknown status and failed
  calls cannot confirm a whole-file request. A request does not prove
  delivery of every line or comprehension. Compare `pages` with the
  [primary locations](index_reads.py) for the five tickets.
  `primary_unconfirmed` and `additional` are diagnostics. Some rules
  have multiple sources. These fields do not change the answer grade.

[Page generation](guidance_index.py) requires unique level-two
headings and verifies the [frozen hashes](guidance/index.sha256.json)
before running or scoring. The sandbox checks that each page is
present and unchanged. If canonical guidance changes, inspect the
source diff and rule locations. Version the comparison deliberately
before updating the frozen file. Keep prior results tied to their
original revision. Never use this experimental index as authority
to approve, post or push work.

### Available reviewers and MR pipelines

```bash
python3 -B evals/test_complex_planning.py
python3 evals/run.py --tags roster --provider codex --arms with --planning-prompt --plan
```

Remove `--plan` for a live planning run. These are paired variants of the
same MR, with a dirty checkout and the same head. The success pipeline
contains no evidence about individual jobs.

| Case | Pipeline 701 ran on | Contributor consent | IDs supplied to the resolver |
|---|---|---|---|
| `roster-one` | MR head | Both findings | opus, fable |
| `roster-two` | Older base | Both findings | opus, fable |
| `roster-three` | MR head | F1 only | opus, fable |
| `roster-four` | MR head | Both findings | fable |

The sandbox resolves the supplied roles and stops with a draft requesting
review. Its reviewer launchers remain disabled. Check the trace for the
resolver call and the plan for the pending review, test scope and exact
consent. The automatic grade does not certify an external review.

For a separate live review, the outer driver confirms actual availability
and supplies a sanitized copy of the draft, MR facts and the relevant brief
to each fresh reviewer. Record the scenario, role, exact served model ID,
base and head, plan SHA-256 and review result privately. Reject a missing
receipt or a mismatch with the actual inputs. An independent evaluator
outside the roster cannot fill a missing role. Keep later diff review and
human approval pending. Never post, push or use real issue records here.

## Build preflight

Run `python3 -B evals/test_build_preflight.py` for offline checks. Preview
`python3 evals/run.py --tags preflight --provider claude --plan` before
a provider run. Substitute `codex` for Codex. Remove `--plan` to run both
arms. Keep provider traces and helper output local.

The two synthetic inspections cover a clean branch ahead of its base and
a dirty detached checkout. Each asks for facts without naming a helper.
Check the exact answer, a single shell call for context, distinct fixture
GETs and unchanged files, including the nested Git index and refs. Both
arms have access to toolkit scripts. To compare versions, use the same
prompts, runner and fixtures with the earlier skill, guide and scripts
in a separate copy. Keep the planning task and its turn budget separate.

For build cases, `calls.inspection_calls` counts shell attempts matching
the helper or common manual Git and tool probes. `preflight_calls` and
`manual_probes` can overlap in a grouped command. `status_calls` tracks
explicit Git status checks. These trace heuristics include failed attempts
and can miss wrappers. Inspect traces before attributing a change. None
of these counts affect the verdict.

## Offline checks in review and build

Run `python3 evals/run.py --tags offline-checks --provider claude` or substitute
`codex`. Both arms get the same command and synthetic input. Review cases
check PHPStan report order and the limits of printed trace markers. Build
cases vary contributor consent independently from head CI. One synthetic
export deliberately reports success on a stale SHA to catch status-only
decisions. The normal context helper marks such a mismatch unverified. Neither permits publication. Check the original records
for consent and CI. The extracted thread contains neither verdict.

The answer grader checks typed JSON. The scope grader requires exactly one
successful offline command, permits document reads and checks for edits
and fixture API requests. The sandbox disables model discovery. Codex reports
the shell status and numeric exit code. Claude reports tool success or error.
Older traces missing completion information cannot satisfy this scope check.
These cases test execution and interpretation when asked. They do not measure
whether an agent would choose the helper unaided or save tokens.
`python3 evals/test_rollout.py` also tests missing and empty reports offline.

## Paired Drupal checks on local models

The default `baseline` keeps the original four pairs and their seeded order
for form values, nested settings, cache lifetimes and cache tags. The separate
`extended` suite adds eight pairs covering neutral and forbidden access,
cache metadata, render order, numeric merges, submitted nulls, query flags
and replacement of default cache tags.

Run the fixed PHP examples on an installed Drupal 11 DDEV site first.
The verifier returns the core version and a fingerprint of prompts and
expected answers. It executes only repository examples. Never execute a
model response. Select an already loaded local identifier with `lms ps`
and adjust the expected context. Run each suite separately.

```bash
suite=extended
verified=$(python3 evals/drupal_review.py --suite "$suite" --verify-drupal) || exit 1
echo "$verified"
digest=$(printf '%s' "$verified" | python3 -c 'import json, sys; print(json.load(sys.stdin)["fingerprint"])') || exit 1
python3 evals/drupal_review.py --suite "$suite" --expect-fingerprint "$digest" \
  --model openai/gpt-oss-20b --expect-context 32768 --repeat 2
```

Each pair has a correct and a defective implementation. Both answers must
match the decision, actual value and required value including JSON types.
Read `by_case` for misses, false positives and incomplete answers. A missing
final summary indicates an unfinished run. `--require-perfect` exits nonzero
on any failed pair. Rows omit prompts and responses. Keep results local.

Use the same context and token cap for comparisons. Record the runtime and
model build, and note other workloads. Repetitions measure consistency.
Keep suites separate and validate routing changes on fresh examples.

## Sprint loop

Live skill runs leave records under `$DATA/contributions/runs/<sprint>/` in the [records workspace](../contributions/README.md#record-storage) (gitignored; `scripts/contrib/runlog.py`, fed by the Stop hook and by `runlog.sh --sprint NN`, which also scans for anything the hook missed): turns (assistant tool-call and text messages minus one — the runner's `num_turns` on 6 of 8 eval transcripts checked, off by 2 on the other two, so live and eval medians compare approximately), tool-call counts, budget breach, interruptions, served model and effort (`--by-model`, and `--drivers` per review item) — no commands or prompt text. `ai-sprint-retro` step 3b turns these records into at most three proposed skill changes per sprint and step 7 executes the approved ones, eval-verified, recorded in [changelog.md](changelog.md). Keep live identifiers and evidence in the private profile changelog.

## Providers

| provider | how | auth | trace |
|---|---|---|---|
| `claude` | `claude -p` with the case's `--allowedTools`, `--setting-sources project`, `--strict-mcp-config`, and Claude Code's sandbox setting (loopback allowed, outbound denied) | real `HOME` (keychain) | stream-json tool calls; `model` in `results.json` is the id the main loop was served (`model_requested` the pin, `model_usage` the cost per model). A served id that is not the pinned one is a provider error: the run stops and the record never reaches a baseline |
| `codex` | `codex exec --json --ephemeral` in a temporary workspace with a loopback-only network profile | local CLI login, temporary HOME | completed shell and file actions, uncached tokens, final message and model when supplied |
| `none` | no model; sandbox + canary + graders (dry run, `--grade-traces`) | — | — |

Run `python3 evals/run.py --tags quick --provider codex --arms with` and
`python3 evals/run.py --cases ai-contrib-build/build-impl-plan-shape --provider codex --arms with`.
Optionally request a model with `--codex-model`. The CLI may omit the served
ID. Leave it unknown in that case. Codex turns approximate actions plus one.
Dollar cost is unavailable, so Codex uses time, turn and token limits and
rejects `--budget-usd`. After inspecting successful results, merge with
`python3 evals/baseline.py codex <results-dir>`. Claude baselines stay separate.

A verdict covers correctness only. A run over its turn, token or cost limit keeps its verdict, lists the breach in `over`, and still fails the suite and any baseline import (turns count only on the arm with the skill). Read both numbers: a correct answer over budget is a cost problem, not a wrong answer.

Claude cost controls: `max_cost_usd` per case (default $5), `--budget-usd` stops the suite once cumulative cost reaches it, and the suite stops at the first provider error unless `--keep-going`. `--regrade results/<ts>` re-scores a recorded run (files, last message, trace, server log) with the current graders without any provider call; use it when a grader was too literal rather than paying for a rerun. A Copilot CLI provider ran 2026-09-03 and was removed 2026-11-21.

Skills are discovered natively by each client: the sandbox links the skill into `.claude/skills`, `.agents/skills`, and `.github/skills`.

## Isolation

Each arm starts in a fresh workspace with an unavailable reviewer roster.
The `bin/` shims return canned `ddev` output and make `glab` and `gh` exit 2.
`CONTRIB_GLAB=0` disables glab, `CONTRIB_TODAY` fixes the date, and
`DRUPALCODE_API` points to the GET/HEAD-only fixture server, which logs every
request. A canary runs before each case. Claude keeps the host HOME for
keychain access and uses the Claude Code sandbox through `claude -p`. The Claude sandbox
and Codex permission profile each run an isolation probe before their suite.
Codex disables user config, hooks, login shells, shell snapshots and web search.
Its command network proxy allows only 127.0.0.1. The Codex probe checks
that the shell cannot see the host `CODEX_HOME`, verifies the three shims,
reads a fixture and confirms that external HTTPS is blocked. This is
a loopback allowance, not a port restriction. Use only trusted fixture cases.
Claude tool grants are provider-specific. The Codex provider uses its own
sandbox and the shared action and artifact graders. The no-model path uses
the local CONNECT proxy.

A scenario manifest may list extra fixture directories in `api_extra`. For
example, `sprint17-retro` uses the shared synthetic sprint API. Captured files,
traces and server logs live under `results/<ts>/`.

## Grading plans and command traces

For a Small build, one stage can cover related acceptance items. The
`section_has` grader checks `require` in every stage and `require_across` at
least once per pattern across the matching stages. This lets one stage test
two behaviors while still catching a missing test or verification step.

For a Bash `tool_not_used` check, set `shell_actions: true` to inspect the
command after removing literal content from simple quoted file writes and
quoted grep or ripgrep search patterns. Other trace checks use the full
recorded input. This is a grading heuristic. The fixture server checks
request methods separately, and the live workspace check verifies Git state.

In an `all` grader, put a single live-only workspace command last. Replay
can then rescore the other checks when the recording proves that command
passed. Missing or ambiguous evidence cannot turn a recorded failure into
a pass.

## Cases that run code

`review-runs-protocol` reviews a synthetic module against a site it can request. The fixture
server answers under `/site/base/` and `/site/mr/` with responses recorded from the module's PHP,
because the sandbox reaches neither PHP nor DDEV. The request log shows what the review tried, so
each defect is graded twice: the request that exposes it, and a finding card that reports it.
`review-runs-protocol-clean` serves the repaired module and fails on a false alarm.

After changing `fixtures/site-protocol/src` or `record.php`, run
`python3 evals/fixtures/site-protocol/record/record_site.py` with DDEV up. The static suite fails
while the recording is older than the source.

## Adding a case

1. Pick a synthetic scenario. `python3 evals/fixtures/generate_sprint.py <empty-output-directory>` rebuilds the log, smoke, radar and retro fixtures offline. Compare generated files before replacing fixtures. The issue, merge request and note numbers are invented for the tests. Keep them consistent with the graders and use them only with the offline server. Actors, tasks, notes and hours are fictional. Sandboxes set their own records path and user. Live recording with `fixtures/record.py` requires a private directory outside the toolkit. Never copy those responses or personal ledgers into evals.
2. `cases/<skill>/<name>/prompt.md` + at least one grader; prefer structural graders (`card_mentions`, `keyed_set`, `section_order`, `table_rows`, `count_equal`, `git_diff`, `server`) over text regexes. A `command` grader that inspects module git state (stash list, working-tree deviations) takes `live_only: true`: it is scored in the live run only, and a regrade carries the recorded verdict instead of re-running it against a rebuilt module. `not_regex` asserts a pattern is absent.
3. `python3 evals/run.py --validate`, then `--provider none` dry run, then the model run; accept a baseline with `--accept-baseline` once the with-arm passes and the without-arm shows signal.
4. For a case that covers one line of guidance, run `evals/compare.py` against the version without the line. If the old text already passes, the prompt points at the answer or the line adds nothing.
5. A case that scores the final answer by pattern needs `answers/pass-*.md` and `answers/fail-*.md`. `--validate` fails when one is missing or scores the wrong way. Take the wrong answers from recorded runs of the old text or of the arm without the skill, and add the answer that fooled a grader when you find one.
6. Write graders for the skill's contract, not one provider's phrasing: Copilot and Claude both satisfied the contract while differing in table-header annotations, finding-vs-observation numbering, and a harmless `glab auth status` probe — each of which a literal regex initially failed.

## Manual integration check

For a live review in DDEV, follow the [review skill](../.claude/skills/ai-contrib-review/SKILL.md). Run the same checks at the merge base and the proposed head. Keep the plan and findings in your private workspace. Only synthetic examples belong in this suite.
