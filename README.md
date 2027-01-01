# Drupal AI Toolkit


A Drupal 11 development environment for the [Drupal AI initiative](https://www.drupal.org/about/ai/initiatives). Six agent skills support triage, review, implementation, logging, hours and retrospectives. The eval suite runs with synthetic inputs. Personal records stay in a separate workspace.

Before sharing files or preparing a public export, run the [local privacy and secret checks](scripts/privacy/README.md). Keep audit reports and personal search terms outside the repository. Follow [evidence collection](contributions/reference/evidence.md) and install the staged evidence check with `python3 scripts/contrib/check_evidence.py --install`.

## License and attribution

The project uses [GPL-2.0-or-later](LICENSE.txt). See [third-party notices](THIRD_PARTY.md)
for upstream sources and the separate Apache-2.0 terms for the Selenium add-on.
This is an independent community project. Drupal is a registered trademark of Dries Buytaert.

## Choose a driver

Choose the client you use. You don't need a running Drupal site to install
the Copilot adapters or run the offline checks.

- **Copilot CLI:** [Choose a workspace and verify skill discovery](contributions/README.md#copilot-setup). The six skills also have a planning-only entry, `ai-contrib-plan`. Activity tracking is optional.
- **Claude Code:** Start at the toolkit root and invoke the skills directly.
- **Codex:** Open the toolkit root and [set up Claude review and verify push protection](contributions/reference/codex.md#one-time-setup).

The project skills under `.claude/skills` are canonical. After edits, run
`ddev composer drupal-ai skills-sync` and `python3 evals/run.py --static`.

## Quick start

Run commands from the toolkit root with Docker running and [DDEV](https://ddev.com)
1.24.10 or newer. **Existing site:** run `ddev start` and `ddev drush status`,
not the installer. If DDEV reports a conflicting project, inspect `ddev list`
and confirm the registered path before changing anything.

**Fresh site only:** Setup reinstalls the site database and rebuilds the AI editors
from the [toolkit’s npm lockfiles](scripts/editors/README.md) inside the web
container. Keep DDEV on loopback.
The development site uses sample credentials and browser sharing has no password.

```bash
scripts/setup.sh
```

The script starts DDEV, installs Composer dependencies, builds the four AI editor packages, installs Drupal from the exported configuration and syncs the agent skills. The site is then at https://drupal-ai-toolkit.ddev.site with the local development login `admin` / `admin`. First check:

```bash
ddev drush status
```

Check for a successful Drupal bootstrap. If Composer reports rejected
GitHub credentials, check the credentials available to Composer inside
DDEV, not your Drupal GitLab login. Retry `ddev composer install` first.
If the initial setup stopped at that step, rerun `scripts/setup.sh` only
while the site is still disposable. Never paste credentials into chat.

The scheduled [clean install](.github/workflows/clean-install.yml) runs on
the default branch in a disposable GitHub runner. It checks startup, locked
dependencies, editor builds, exported configuration, the Drupal and PHP
versions, and AI unit tests. The verification script expects a fresh checkout
without a records pointer. Never run the installer against a working site
whose database you wish to keep.

Optional afterwards: an Anthropic key as `ANTHROPIC_API_KEY=…` in `.ddev/.env` (gitignored, then `ddev restart`), or LM Studio on the host (`scripts/local-ai/start-local-ai.sh --dry-run drupal-ai`; see [contributions/reference/local-models.md](contributions/reference/local-models.md)). The rest of the environment — source checkouts, providers, testing commands — is in [CLAUDE.md](CLAUDE.md), which is the agent context file and client-neutral despite the name.

CI audits the Composer lock and all four editor locks on pull requests,
pushes to `main` and a weekly schedule. To run the checks locally, use
`ddev composer audit --locked` and `ddev exec node scripts/editors/manage.mjs audit`.

## Contribution records

The toolkit and offline evals work without a private checkout. For local-only ledgers, `python3 scripts/contrib/data_dir.py --init` creates an empty, ignored `.contrib-data/` by default. For Copilot tracking, [connect a separate private checkout](contributions/README.md#record-storage). If you already use `.contrib-data/`, [copy your local records](contributions/README.md#migrate-local-records) before switching. All sprint TODOs, issue directories, profiles, ledgers and run logs below are relative to the resolved directory. Shared templates and references remain here.

## The sprint cycle

Sprints usually last two weeks, but the ledger header gives the actual dates. Labels (`<year>SprintNN`) span the whole DrupalCode group.

| Step | Skill | Reads | Writes |
|---|---|---|---|
| Triage | `ai-sprint-radar` | sprint labels instance-wide, the expertise profile, the ledger | `SPRINT-NN-TODO.md` |
| Review | `ai-contrib-review` | issue, MR, pipeline, notes (one script call), the module checkout | `contributions/issues/<iid>/` (plan, claim ledger, manual tests, drafts ending with the AI-use statement); the user posts them by hand |
| Build | `ai-contrib-build` | the same context plus the issue's acceptance criteria | `contributions/issues/<iid>/IMPL-PLAN.md`; local commits, fork branch, MR after approval |
| Log | `ai-contrib-log` | our own GitLab activity and note bodies | the sprint ledger, its generated blocks, `contributions/history.md` |
| Hours | `ai-sprint-hours` | the sprint ledger, post times of our notes | nothing: a per-day hours table in local time, printed in chat |
| Retro | `ai-sprint-retro` | ledgers, history, expertise profile, run records | sprint totals, the next ledger, approved profile and skill changes, `evals/changelog.md` |

Two Stop hooks in `.claude/settings.json` close the loop: one warns when GitLab activity is not yet logged, one records each skill run (turns, tool calls, budget breaches, interruptions) for the retro.

## The skills

Canonical location `.claude/skills/<name>/SKILL.md`; the same files are discovered from `.agents/skills/` by any [Agent Skills](https://agentskills.io/specification) client, with VS Code Copilot prompt adapters in `.github/prompts/`. Every external write is approval-gated and no skill merges anything. Scripts collect facts and models judge them: each skill names the exact `scripts/contrib/*.sh` call for every fetch and carries a call budget the evals enforce.

In Claude Code, `/sprint-radar`, `/sprint-log` and `/sprint-hours` run the radar, log and hours skills on Sonnet 5.6. Start them in a new session.

### ai-sprint-radar — [SKILL.md](.claude/skills/ai-sprint-radar/SKILL.md)

- **Purpose**: rank the current sprint's queue — reviewable MRs before pickups, then high-value off-sprint issues — against an optional private expertise profile (fit, urgency, verifiability).
- **Loads when**: invoked by name, or asked what to work on this sprint, or asked to refresh the sprint TODO.
- **Output**: a ranked chat report and `SPRINT-NN-TODO.md`, regenerated; "In flight" comes from the ledger.
- **Write boundary**: read-only against GitLab.
- **Hands off**: pickups to `ai-contrib-build`, reviews to `ai-contrib-review`.

### ai-contrib-review — [SKILL.md](.claude/skills/ai-contrib-review/SKILL.md)

- **Purpose**: review an MR on executed evidence, not reading: pinned tree, control run at the merge-base, invariant scenarios, mutation-testing the MR's own tests, then a claim ledger where every finding cites `path:line` or a command.
- **Loads when**: invoked by name, or asked to review or test an MR from the initiative queues, or from a radar "Review MRs" item.
- **Output**: `PLAN.md`, `LEDGER.md`, `MANUAL-TESTS.md`, and the two-comment report with the AI-use disclosure; a Checkpoint A pause after Phase 0 before any long work; a reviewer roster (secondary, final-adversarial, confirmation, and a cold read of the whole MR by a model that sees none of our notes) from [REVIEWERS.md](REVIEWERS.md), never the author's own context.
- **Write boundary**: read-only against GitLab; hands the user the texts, issue (and MR, when applicable) URLs and label lines to post by hand.
- **Hands off**: `ai-contrib-log`.

### ai-contrib-build — [SKILL.md](.claude/skills/ai-contrib-build/SKILL.md)

- **Purpose**: implement an issue or a fix round on someone else's MR with the review discipline applied to authoring: acceptance ledger from the issue, staged plan with a test and a verify line per stage, baseline reproduction before any fix, reverse-mutated tests, CI-parity lint per stage, a self-authored adversarial pass before publishing.
- **Loads when**: invoked by name, or asked to work on, fix, or pick up an initiative issue, or to push fixes onto an MR under review.
- **Output**: `IMPL-PLAN.md`, `MR-TEXT.md`, the commits.
- **Write boundary**: commits locally after approval. The user pushes the branch and submits the MR, comments and labels.
- **Hands off**: `ai-contrib-log`.

### ai-contrib-log — [SKILL.md](.claude/skills/ai-contrib-log/SKILL.md)

- **Purpose**: turn our posted GitLab activity into dated ledger lines (what the note did, evidence ids) and ask for hours once; the ledger is the source of the hours reported to the initiative (its Sprint h column: items labelled for the current or an earlier sprint; off-sprint and own-project hours are logged on their own tracks, not reported).
- **Loads when**: invoked by name, after posting a review or MR, when asked to log hours, or when the Stop hook reports unlogged activity.
- **Output**: activity lines in `contributions/<year>-sprint-NN.md`, refreshed generated blocks and `history.md`.
- **Write boundary**: read-only against GitLab; never invents hours.
- **Hands off**: nothing; the retro reads the ledger.

### ai-sprint-hours — [SKILL.md](.claude/skills/ai-sprint-hours/SKILL.md)

- **Purpose**: show a sprint's logged hours per day in local time (EST/EDT by default); the ledger stores UTC days, so each entry is placed on the day its note was posted.
- **Loads when**: invoked by name, or asked for sprint hours by day or in EST.
- **Output**: the markdown table `scripts/contrib/hours.sh [--sprint NN] [--tz ZONE]` prints, with day shifts and entries lacking a post time listed below it.
- **Write boundary**: read-only against GitLab and the ledger.
- **Hands off**: `ai-contrib-log` for `?h` lines.

### ai-sprint-retro — [SKILL.md](.claude/skills/ai-sprint-retro/SKILL.md)

- **Purpose**: close a sprint on evidence: refresh every item's outcome, write totals, propose profile changes (domain weights, checkout table, scope, vocabulary) and skill changes from the run records, open the next ledger with carry-overs.
- **Loads when**: invoked by name, or asked to close or retro the sprint, or when the radar detects a rollover.
- **Output**: sprint notes, `history.md`, the next ledger, one approval table; approved skill hypotheses run as staged git transactions gated by the evals and land in [evals/changelog.md](evals/changelog.md).
- **Write boundary**: read-only against GitLab; never commits.
- **Hands off**: `ai-sprint-radar` for the new sprint.

## Evals

A skill is text, and text changes regress silently. The suite in [evals/](evals/README.md) runs each skill in an isolated sandbox against synthetic GitLab fixtures and a synthetic module with planted defects, then grades the files it produced.

| Tier | What | Cost | Run |
|---|---|---|---|
| static | structural assertions on the skill files, link check, python tests | none, CI runs it on pull requests and pushes to main | `python3 evals/run.py --static` |
| artifact | the skill runs headless in the sandbox; its files, last message, and trace are graded | tokens | `python3 evals/run.py --cases '<skill>/*' --provider claude` |
| knowledge | single-turn rule questions | small | same runner |

Use `python3 evals/run.py --static` before reviewing changes. The `quick` subset
is the pre-merge model check. Live providers run the task with and without the
skill by default. Cases tagged `calibration` test recognition of a rule.
For workflow changes compare `--tags workflow` and `--tags behavior`. Inspect
unexpected differences in the answers, tool traces and final files. Baselines
are provider-specific. Regrade prior captures and explain any changes before
accepting fresh results. See the [workflow experiments](evals/README.md#workflow-experiments)
and [paired Drupal checks](evals/README.md#paired-drupal-checks-on-local-models).

Measured on 2026-09-04 with earlier fixtures (historical per-case verdicts and turns in `evals/baselines/claude.json`; dollar figures are nominal API-equivalent cost):

| Metric | Before the goal passes | After |
|---|---|---|
| with-arm cases passing | 19 / 19 | 20 / 20 |
| signal cases (pass only with the skill) | 2 | 5 |
| full with-arm suite, cost / turns | $16.00 / 352 | $13.05 / 302 over 20 cases; the 19 comparable cases $12.35 / 292 |

The loop that keeps this going: live skill runs leave records under `contributions/runs/` (gitignored), the retro proposes at most three hypotheses per sprint, and each one is accepted only when its targeted eval passes at or below the baseline cost.

## Working here

1. Pick an issue from the initiative queues (the radar does this), assign it to yourself, comment an estimate such as `ETD 1d`.
2. Create the issue fork on drupalcode; the build skill adds it as a remote in the module checkout and checks out the issue branch.
3. Commit as `Issue #<number>: <description>` under Drupal coding standards; open the MR against the issue's target branch with a problem statement and test steps.
4. Disclose AI assistance in the MR or comment; credit is self-service through drupalbot's "Attribute your contribution" link.
5. Log it: `ai-contrib-log`.

Initiative onboarding, meetings, and policies: [ONBOARDING.md](ONBOARDING.md). Contribution guide: https://project.pages.drupalcode.org/ai/1.4.x/contribute/.

For a **toolkit pull request on GitHub**, check `gh auth status` and
`gh repo view --json nameWithOwner,viewerPermission` from the toolkit.
Git, Copilot and the GitHub CLI can use different accounts. A successful
Git push does not establish that `gh` can open a PR from that branch.

CI parity from the host, one module or path at a time:

```bash
ddev composer test -- <path>    # PHPUnit with core's config
ddev composer cs -- <path>      # phpcs Drupal + DrupalPractice
ddev composer stan -- <module>  # phpstan with the module's config
ddev composer spell -- <module> # cspell as drupal.org CI runs it
```

Not in git: the module checkouts under `web/modules/contrib/` (composer re-clones them at the locked commits; in-flight issue branches live in drupalcode issue forks), the database (throwaway; `config/sync` is the source), `evals/results/`, `contributions/runs/`, `.ddev/.env`, and `REVIEWERS.local.md`.

## Tools

Required for the site: Docker and DDEV (composer, drush, PHP, and the database run inside it).

Optional, by workflow:

- **Skills**: Claude Code or any Agent Skills client; `glab` authenticated for git.drupalcode.org (note bodies and posting), `jq`, `python3` 3.11+, a drupalcode SSH key ([sign-in steps](ONBOARDING.md#sign-in-to-drupal-gitlab)).
- **Reviews**: the reviewer roster in [REVIEWERS.md](REVIEWERS.md) — the codex reviewer MCP for plan and diff review, fresh Claude agents for the adversarial pass; per-machine overrides in `REVIEWERS.local.md`.
- **Providers**: LM Studio on the host (`scripts/local-ai/start-local-ai.sh --dry-run drupal-ai`, [local-models.md](contributions/reference/local-models.md)), or an Anthropic key through the Key module.
- **Evals**: `python3` 3.11+; `node`/`npx` for cspell.

Composer prefers source checkouts for the modules listed under `config.preferred-install` in [composer.json](composer.json). Before branching, run `git -C web/modules/contrib/ai rev-parse --show-toplevel` (substitute your module). The path must end at the module itself, not the toolkit. `core-dev` (PHPUnit), `coder` (phpcs), and `ai_best_practices` (syncs contrib skills into `.agents/skills/`) are dev dependencies. Agents may not run `composer require`.

## Documentation map

| File | Answers |
|---|---|
| [CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md), `GEMINI.md` | agent operating context: environment, sync, testing, workflow (client-neutral; the other two point here) |
| [ONBOARDING.md](ONBOARDING.md) | the initiative: workstreams, Slack, meetings, first MR, policies, bookmarks |
| [contributions/README.md](contributions/README.md) | ledger schema, vocabularies, harvest scope, run records |
| [evals/README.md](evals/README.md) | tiers, case format, providers, isolation, adding a case |
| [REVIEWERS.md](REVIEWERS.md) | which model or tool plays each reviewer role, and the ids to disclose |
| [contributions/reference/](contributions/reference/) | drupalcode mechanics, CI parity, AI Compliance box and statement (`tooling.md`); checklists by MR type (`invariants.md`) |
| [contributions/templates/](contributions/templates/) | review and build scaffolding (plan, ledger, manual tests, MR text) |

## Guardrails and policies

- Drupal's [policy on AI use when contributing](https://www.drupal.org/docs/develop/issues/issue-procedures-and-etiquette/policy-on-the-use-of-ai-when-contributing-to-drupal) requires disclosure of significant AI use. The build skill ticks the ai module MR template's AI Compliance box; every other posted text ends with an "AI disclosure" details block that holds a statement in the policy's example form, `AI-Generated: Yes (…)`, drafted by the skill and edited by the user from a fact checklist naming the model ids actually run, verified against the roster (a module's own `docs/contribute/ai_review.md` can add a table layout and a checkbox that the user confirms; issue notes there carry only the checkbox, and the statement stays on the MR comment; see `contributions/reference/tooling.md`). Evidence goes in details blocks or attachments, never a link into this repository.
- Confirm dependency changes with the user before editing Composer requirements.
- Eval runs are isolated: fresh workspace and home, shimmed `glab`/`gh`/`ddev`, a fixture server instead of GitLab, no outbound network.
- The [Drupal Code of Conduct](https://www.drupal.org/dcoc) applies in the queues and in Slack.

## Limitations

- Offline evals exercise the workflow with fixtures. Run Drupal tests in DDEV for runtime behavior.
- Claude and Codex have separate baselines. The Copilot adapters are ungraded.
- The fuller improvement loop (outcome facts from GitLab, autonomous edits) remains deferred.
