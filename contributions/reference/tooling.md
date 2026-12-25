# drupalcode mechanics (review and build)

Verify before relying on anything platform-specific — drupal.org is mid-migration. Shared by `ai-contrib-review` and `ai-contrib-build`.

Use [evidence collection](evidence.md) for every capture, summary and handoff.

## API and auth

- Project paths are `projects/project%2F<name>` (issue forks: `projects/issue%2F<name>-<iid>`). `scripts/contrib/context.sh` (issue + MRs + pipeline + notes), `lookup.sh` (many refs), and `sprint.sh` (sprint totals) encode this and honor `DRUPALCODE_API` / `CONTRIB_GLAB`; never list `/projects` to discover a path or fetch these endpoints one curl at a time.
- `GITLAB_HOST=git.drupalcode.org glab api '<path>'` for authed calls; issue/MR reads are public, note bodies need auth. Token lives in `~/Library/Application Support/glab-cli/config.yml` (macOS; NOT `~/.config/glab-cli/`).
- Labels/state: GitLab quick actions don't work for contributors. Use drupalbot on the **issue** (`/do:assign me`, `/do:label ~"state::needsWork"`, `/do:unassign me`; ignored on MRs). The `PUT projects/:id/issues/:iid` label endpoint works with the glab token but is not used: labels are posted by hand like everything else ("Posting" below).
- Attachments are publication. Prepare a sanitized local file and tell the user where it is. The user decides whether to attach it in the project UI. Never upload drafts, scrape upload URLs or work around an access restriction.
- Follow the project’s Issues link before choosing a workflow. Projects may use GitLab work items or a Drupal.org queue. Keep the canonical link and follow that project’s review and credit procedures. The GitLab commands below apply only to migrated projects.

## Build preflight

After the initial issue context, run from the toolkit root against a trusted local
module checkout. Substitute the confirmed local base ref or commit.

```bash
python3 scripts/contrib/build_preflight.py web/modules/contrib/ai refs/remotes/origin/1.5.x
```

The single JSON object describes the current checkout and the base separately.
`branch: null` means detached HEAD. `dirty` covers Git-visible staged, unstaged
and untracked changes. Keep filenames and branch names private. This is a
point-in-time observation. Repeat after a checkout or external change.
It does not grant consent or permission to switch branches.

`base_files` and `base_ci` describe the pinned base. Check `truncated` and
`total` before inferring absence. CI candidates are literal lines containing
`OPT_IN_TEST_*` set to 0 or 1. Comments, includes, indirection and job scope
need human inspection. Check the pinned CI file and current pipeline before
claiming coverage. Host PATH and toolkit executable flags do not verify DDEV
health, installed versions or test results.

The helper never fetches or invokes the detected tools. It uses isolated Git
configuration, preserves the global ignore file and disables optional index writes.
Partial clones, submodules, hidden index entries, in-progress Git operations,
local clean filters, ambiguous revisions, ownership warnings and changing
checkouts require manual review. A failed inspection blocks backup, branch
changes and tests in that checkout. Resolve the cause with the user before
retrying. Plain Git status can hide edits or run a configured filter.
For read-only planning, use independently verified pinned sources and label
missing facts. Keep raw output out of records and commits.

At the point of an authorized branch change, repeat the same command with the
original base ref. Stop on any failure, a dirty tree or a change to `head`,
`branch` or `base`. Back up the verified HEAD SHA without force. Stop if
the backup name exists or creation fails. Keep the backup and switch together.
If interrupted, verify again before switching. Use `git switch --no-overwrite-ignore`
with the intended target. Stop on any collision or unsupported option.
The backup covers committed history only. These checks cannot lock out
concurrent changes.

## Environment

- Issue fork remotes over **https**; SSH auth fails for forks. Fork push access for conflict resolution is granted by the author via the fork's members page.
- `drush php:script` needs the file copied INTO the project — the container can't see the host scratchpad. Agent runs from drush need `account_switcher` → uid 1; plain `drush ev` runs anonymous and tools fail on permissions.
- `ddev snapshot` per phase; every restore wipes sessions → `ddev drush uli --uid=1` before any admin page.
- Browser pane works on the `127.0.0.1:<port>` ddev bind (`docker ps`), not on `*.ddev.site` (subresources blocked). Headless screenshots: Chrome `--headless=new` with a persistent `--user-data-dir` logged in via one `drush uli` link; poll for the file, then kill (an updater keeps the process alive).
- Hybrid manual pass: agent drives the pane + terminal, user watches and confirms per part, tests in their own browser in parallel.
- Shell (zsh): write `git show "${SHA}:path"` with braces and quotes — bare `$SHA:src/…` is parsed as a history modifier; quote globs (`--include='*.php'`); a bare word of `=` signs (`echo =====`) is an equals-expansion. Never put a control byte (NUL, 0x00) in a command — write hostile payloads to a file with python and `--data-binary @file`.
- JS builds: the dependency gate blocks agent-run `npm install`/`yarn install` even for a module's own lockfile. `npm run build` alone works when `node_modules` already exists (ai_ckeditor has it); if it does not, ask the user to run the install.
- ai_agents MRs default to target 1.3.x — set the target explicitly; retarget via the MR settings, no rebase needed.

## Author mechanics (ai-contrib-build)

The `drupalorg` CLI (`drupalorg-work-on-issue`, `drupalorg-cli` skills) is optional and not installed here; everything below is plain git + glab + drupalbot.

- Claim: `/do:assign me` and an `ETD <n>d` comment on the issue, posted by the user in the browser ("Posting" below); the skill hands over the exact lines.
- Fork: `/do:fork` on the issue if none exists (drupalbot creates `issue/<project>-<iid>`); "Get push access" on the fork's page for someone else's fork. Remote: `git remote add <project>-<iid> https://git.drupalcode.org/issue/<project>-<iid>.git` — **https only**; SSH auth to forks fails. If `drupalorg-work-on-issue` runs, decline its SSH-conversion offer.
- Branch: `<iid>-<slug>` from the issue's target branch (`git fetch origin <target>` first). Commits: `Issue #<iid>: <what>`; one commit per stage / per review finding on a fix round.
- Commit identity: the git default only (`git config user.name` / `user.email` — the email is one of the drupalcode account's verified emails and commits are SSH-signed with the key registered there). Never pass `-c user.name=…`, `-c user.email=…`, `--author`, or `--reset-author` with another identity: a committer email the account has not verified makes GitLab show the signature as **Unverified**. Check before hand-over: `git log --format='%an <%ae>' <base>..HEAD` shows one identity, and after the push `glab api projects/issue%2F<project>-<iid>/repository/commits/<sha>/signature` reports `verification_status: verified`.
- Pre-push check (agent): remote url starts with `https://git.drupalcode.org/issue/`, branch name starts with the iid, no `backup/` refs pushed, tree clean, identity check above.
- The user runs all drupalcode pushes. Print the exact command in a ```bash block, one command per block, with `--force-with-lease=<branch>:<expected sha>` whenever history is rewritten. After the user says "pushed", fetch, confirm the remote head and read the pipeline.
- The shared [push gate](../../scripts/contrib/push-gate.sh) blocks agent pushes to every destination. The user runs all pushes in a separate terminal. Give the exact command in a bash block, then verify the remote head after confirmation. Never bypass push hooks.
- MR: give the user the create-MR link from the push output. The user verifies the project and target branch in the browser, opens the MR and updates the CI line after checking the pipeline for the published revision.
- CI matrix: `OPT_IN_TEST_PREVIOUS_MAJOR`, `OPT_IN_TEST_MAX_PHP`, `OPT_IN_TEST_NEXT_*` in the module's `.gitlab-ci.yml` define what "green" means; local runs cover one Drupal/PHP only. Pipelines fire on push only (API triggers are blocked on drupalcode).
- Never merge or RTBC our own MR; set `state::needsReview` and let the maintainer review. Design deviations get a note to the author before or with the push.
- Existing MR. Before adding AI-generated code, obtain consent from the contributors on the issue. Ask the user to request permission and wait for an affirmative reply covering the proposed AI-assisted change. Push access, silence, an announcement or a general invitation to contribute are insufficient. Record the reply link and agreed scope in the private IMPL-PLAN.md. For a fix round on another contributor’s MR, the user also posts the announcement approved at Checkpoint B identifying the findings, commits and assistance. Keep disclosure separate from consent.

## CI parity (local)

drupal.org CI runs phpcs, phpstan, cspell (eslint/stylelint when the module has JS/CSS), PHPUnit. Local equivalents, all via the container:

- `ddev composer cs -- <path>` applies Drupal and DrupalPractice. The [upstream PHPCS template](https://project.pages.drupalcode.org/gitlab_templates/jobs/phpcs/) defaults to Drupal. Report extra local rules separately unless the project also enforces them.
- `ddev composer stan -- <module>` — phpstan with phpstan-drupal, deprecation rules and the PHPUnit extension (auto-loaded by `phpstan/extension-installer`; the wrapper adds no `includes`, a duplicate include is a fatal phpstan 2 error that analyses zero files), using the module's own `phpstan.neon(.dist)`; CI-like level-1 default when absent, which like drupal.org's template ignores `Unsafe usage of new static()`. A run that prints only the "included multiple times" warning analysed nothing. `class.notFound` for a module's optional dependency (e.g. `Drupal\webform\*` in ai_agents) means CI installs that require-dev and we don't — install it locally or ignore, not a code defect.
- `ddev composer spell -- <module>` — cspell as the gitlab_templates job runs it (template `.cspell.json` + `prepare-cspell.php` with the module's `_CSPELL_WORDS` / `_CSPELL_IGNORE_PATHS`, run from the module root). Unknown words go into the module's `_CSPELL_WORDS`, not a local dictionary.
- eslint/stylelint: `cd web/core && yarn install` once, then core's configs; only when the MR touches JS/CSS.
- `ddev composer test -- <path>` — PHPUnit; compare counts with the MR pipeline.

Record whether the module configuration or a fallback supplied the PHPStan rules and how many files were analyzed. Compare enabled jobs with the project pipeline before calling a check equivalent. See [Drupal PHPStan jobs](https://project.pages.drupalcode.org/gitlab_templates/jobs/phpstan/).

Choose the narrowest [Drupal test type](https://classic.drupal.org/docs/develop/automated-testing/types-of-tests) that exercises the affected behavior. Use a unit test for pure logic, a kernel test for storage or plugin integration, a functional test for booted pages and permissions, and FunctionalJavascript for AJAX or focus changes. Demonstrate the regression against the base and the fix. For a browser issue also confirm keyboard operation, visible focus, accessible names and any status announcement after rebuild.

## Review tooling

- codex `review_diff` in range mode with the working tree on the BASE branch → mass false positives ("class missing"). Check out the head branch first, or use `verify_claim` with `context_globs`.
- Model names for the AI disclosure: read the real id from the session log (`~/.codex/sessions/<date>/rollout-*.jsonl` → `"model"`), not from plugin docs (they said GPT-5.4; the CLI ran gpt-5.6-sol).
- Local models (`local` roster id): identifiers, the Qwen3.8-27B reasoning-effort rule, access paths, and delegation boundaries are in [local-models.md](local-models.md). The disclosure id is the HF repo id from `REVIEWERS.md` "Disclosure ids", never the LM Studio identifier.
- Stored prompts (`ai_agent_decision.prompt_used`) are ground truth for context injection; enable `debug_logging` + `usage_tracking_enabled` first.

## Policy and credit

- AI-use disclosure is mandatory: [policy](https://classic.drupal.org/docs/develop/issues/issue-procedures-and-etiquette/policy-on-the-use-of-ai-when-contributing-to-drupal) (updated 2026-12-15). "Significant" = entire functions, classes, architectural scaffolding, or extensive documentation blocks; single-line autocomplete and syntax fixes are exempt. Disclosure is owed regardless of how thoroughly the output was reviewed. Every comment, MR description, or issue summary a skill drafts is significant AI text.
- Template first: where the project's MR template has an **AI Compliance** section (ai has one; ai_agents and mcp_server do not), the MR description ticks exactly one box and adds no second statement. Everywhere else the text ends with a statement in the policy's example form (our house convention, below). The ai issue templates ask for AI-generated issue text to be noted in a comment: an issue we file gets the statement in its first comment.
- Anti-patterns the policy names and where our skills guard against them: adding AI-generated code to an existing MR without prior contributor consent (Author mechanics); rewrite proposals beyond the MR (review "Findings bar"); maintainer feedback left unanswered (radar "reply pending"); unreviewed model output posted as our words (Checkpoint C).
- Some maintainers (kepol) still use a `- [x] AI assisted …` checkbox; the policy line replaces it in our texts.
- Credit is self-service: drupalbot's first note on each issue has an "Attribute your contribution" link; the maintainer grants credit at fix time. Track it with the `credit:` checkbox in the sprint ledger.

## AI Compliance (MR description on a project whose template has the section)

Tick exactly one box:

- **AI Generated Code** — the default for `ai-contrib-build` work: the skill wrote the code and tests; the user read, ran, and approved them.
- **AI Assisted Code** — only when the user wrote most of the diff by hand and says so.
- **Vibe Coded** — never; the skill forbids functional-only review.

## Posting (all projects)

Every issue and MR post — review comments, manual-test reports, fix-round announcements, drupalbot commands (`/do:assign me`, `ETD`, `/do:fork`, `/do:label`) — is made by the user by hand in the browser. The user also creates MRs and updates their descriptions. Skills never write to GitLab. Respect rate limits on reads and obtain infrastructure approval before introducing active automation. Never use `glab api … notes` or a label `PUT`. Reads (`context.sh`, `notes.sh`, `harvest.sh`) stay as they are. Reviews go on the **issue**, not the MR (drupal.org convention: the issue is the record for status and credit; MR comments are for inline code threads). The hand-off the skill prints at the posting checkpoint: the issue URLs in posting order, the supporting draft for each, label lines as a separate note and a reminder to verify claims, write the post in the user's own words and check the disclosure. The hand-off ends with each issue's attribution link ("Policy and credit" above); self-attribute right after posting. After the user says "posted", the skill fetches the note ids, saves `posted-<n>.md`, and logs; `credit:` is ticked only when the user says they attributed.

## Statement (every other posted text)

Form: `AI-Generated: Yes (…)` as the last line. The skill drafts it from the fact checklist below as the last line of every text it hands over, and asks the user in chat to edit the sentence before posting. Draft only the factual parts from facts at hand, never a `<…>` placeholder. A fact the skill does not have (a pipeline URL nobody captured) is left out of the sentence; a model id comes from the fallbacks in `REVIEWERS.md` "Disclosure ids". At Checkpoint C — and at Checkpoint B for anything published between B and C: the MR description on a project without an AI Compliance section, a fix-round announcement — the skill prints the checklist next to the draft:

- model ids from the resolved roster (`Reviewers:` line in PLAN.md / IMPL-PLAN.md, an optional role that resolved to `none` is not named; codex from `~/.codex/sessions/<date>/rollout-*.jsonl` → `"model"`, or the id the user states from that log; never plugin docs; `cold-read` from `served` in `evidence/cold-read.summary.json`, named only when its `status` is `ok`). A role that inherits the session model (`agents`, `client`) discloses the drafting session's own model id. The drafting session's id and effort are the ones served, not the ones the session believes it has: `scripts/contrib/runlog.sh --sprint <NN> --drivers` prints them per review item from the transcript (driver, effort, fresh-pass models, fallbacks); a fallback or a model change in that row is named in the statement, and so is a served driver that differs from the `--driver` the roster was resolved with (the audit pairing was then chosen for the other model);
- what was generated: the review text and its evidence commands · the code and tests · the issue text;
- how it was verified — only what has already happened when the statement is drafted: at B, local facts (each new test fails without its fix; suites and static checks green; live replay) · at C, the same plus the pipeline result (id and status; its URL only when one was captured) · for a review, every finding reproduced locally before posting · for an issue, computed values re-checked. A statement never claims CI before it ran;
- a reminder that the user must personally review the work and state their responsibility in their own words. Never attest on their behalf.

The skill checks that the statement starts with `AI-Generated: Yes (` and names exactly the ids that ran (the `Reviewed by:` line) and none that did not, then records the version the user actually posted in `posted-<n>.md`.

Evidence never links into the private records repository (a maintainer cannot open `$DATA/contributions/issues/<iid>/`): only sanitized commands, outcome summaries and reviewed illustrations go in `<details><summary>` blocks in the comment or as an attachment (Uploads, above). Length outside details blocks: review comment ≤ 500 words and ≤ 6 lines per finding; manual-test report ≤ 300 words; MR description ≤ 400 words; push or issue comment 3–8 lines. Longer material moves into a details block or an attachment.
