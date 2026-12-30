# CLAUDE.md

Development environment for Drupal AI initiative contributions.

## Environment

- DDEV (drupal11, PHP 8.4, docroot `web/`), site at https://drupal-ai-toolkit.ddev.site, admin/admin.
- Drupal 11.4 via `drupal/recommended-project`; `minimum-stability: dev` with `prefer-stable`.
- `drupal/ai` (1.5.x-dev), `drupal/ai_agents` (1.4.x-dev), `drupal/ai_ckeditor` (1.5.x-dev), `drupal/ai_context` (1.0.x-dev), `drupal/ai_integration_eca` (1.0.x-dev), `drupal/mcp_server` (2.x-dev), `drupal/mcp_server_oauth` (1.x-dev), `drupal/mcp_server_tool_bridge` (1.x-dev), `drupal/tool` (1.0.x-dev), and `drupal/tool_belt` (1.0.x-dev) install via `preferred-install: source` — they are **real git clones** from git.drupalcode.org at `web/modules/contrib/{ai,ai_agents,ai_ckeditor,ai_context,ai_integration_eca,mcp_server,mcp_server_oauth,mcp_server_tool_bridge,tool,tool_belt}`. Run git commands there; everything else is dist.
- Outside-AI stack (`tool`, `tool_belt`, `mcp_server`, `mcp_server_tool_bridge`, `mcp_server_oauth`). Verification needs no LLM: kernel/unit suites on standard `gitlab_templates` CI, plus `ddev drush tool:list` / `tool:run`. Tool plugins live in `tool_belt`'s submodules (`tool_belt_content`, `_entity`, `_system`, `_user`, `_workspace`, `_content_translation`) — enabling the umbrella module alone registers nothing.
- `drupal/mcp_server_oauth` is **not installable from packages.drupal.org**: its `.info.yml` dependency `simple_oauth_21:simple_oauth_client_registration` is mistranslated by drupal.org packaging into a nonexistent `drupal/simple_oauth_client_registration`. composer.json carries a `vcs` repository for it, listed **before** packages.drupal.org so the git composer.json wins. Upstream fix needed (contribution opportunity). It pulls in `simple_oauth` 6.1.1, `consumers`, and `e0ipso/simple_oauth_21` as dist.
- MCP Server 2.x at `c4c362b` (beta9 + one documentation change) requires `mcp/sdk` ^0.10, locked at 0.10.0. MCP Server OAuth requires beta9 or newer for prompt permissions. Keep these pins compatible when switching revisions. MCP Server `41b50f6` needs SDK 0.9.0 and `c5201fb` needs 0.8.1. The 2026-12-24 security refresh locks core at 11.4.15 and keeps Symfony on 7.4. `masterminds/html5` is aliased (`2.13.1 as 2.12.1`) for GHSA-qx53-78cf-2vg2, because `drupal/core-recommended` 11.4.15 only allows 2.12.x. Remove it from composer.json once core allows 2.13.1. Composer leaves a source clone on a separate review head in place. Preserve review work before checking out the locked revision and running `ddev composer install`.
- Optional providers include LM Studio on the host and Anthropic via the Key module. See [local models](contributions/reference/local-models.md).
- Dev tooling: `drupal/core-dev` (phpunit), `drupal/coder` (phpcs), and `drupal/gin` (admin theme for theme-specific UI checks; enable per session with `drush theme:enable gin && drush cset system.theme admin gin`, not exported) in require-dev.
- `drupal/ai_best_practices` (require-dev, composer plugin): community-canonical AI-agent guidance. Maintains the marker block in `AGENTS.md` (read it; don't edit inside markers) and aggregates Agent Skills from contrib modules into `.agents/skills/` (45 synced on 2026-12-14, mostly from contrib, incl. `drupalorg-work-on-issue`, `drupal-gitlab`, `create-ai-provider`, plus copies of the six project skills from `.claude/skills/`, a benign duplicate noted in `ai_best_practices.yaml`; a skill description containing `: ` must be quoted or the plugin marks it invalid). Commands: `ddev composer drupal-ai skills-list|skills-sync`. Config: `ai_best_practices.yaml`.

## Reproducibility & sync

- Config exported to `config/sync` (committed). Fresh machine: clone, then `scripts/setup.sh` (ddev start → composer install → [isolated editor builds](scripts/editors/README.md) with `ddev exec node scripts/editors/manage.mjs build` → `drush site:install --existing-config`). DB is throwaway; never sync it.
- The source checkouts listed above are NOT in this repo — composer re-clones them from git.drupalcode.org at locked commits. In-flight issue branches sync through drupalcode issue forks, not this repo.
- Secrets: `ANTHROPIC_API_KEY` in `.ddev/.env` (gitignored) → Key entity `anthropic_api_key` (env provider) → Anthropic provider. Never commit keys.
- Host tool prerequisites (any machine): ddev/Docker, `glab` authenticated for git.drupalcode.org, `jq`, `python3` ≥ 3.11 (contributions scripts), `node`/`npx` (cspell), drupalcode SSH key. The `drupalorg` CLI is optional (not installed; the build skill uses git + glab + drupalbot). Agent client is interchangeable — Copilot reads AGENTS.md + `.claude/skills`/`.agents/skills` natively; the ai-sprint-radar skill has a Copilot prompt adapter in `.github/prompts/`.
- Testing and CI parity: `ddev composer test -- <path>` (PHPUnit via core config; SIMPLETEST_* env set in .ddev/config.yaml), `ddev composer cs -- <path>` (phpcs), `ddev composer stan -- <module>` (phpstan with the module's config), `ddev composer spell -- <module>` (cspell as drupal.org CI runs it). FunctionalJavascript tests run locally through the `ddev/ddev-selenium-standalone-chrome` add-on (2.2.1, committed under `.ddev/`, requires DDEV ≥ 1.24.10), which sets `MINK_DRIVER_ARGS_WEBDRIVER` for the `selenium-chrome` service; Drupal 10 is CI-only (local phpstan and suites cover the current major). Dev UIs enabled: AI API Explorer, AI Agents Explorer.

## Contribution workflow (drupal/ai ecosystem)

Guide: https://project.pages.drupalcode.org/ai/1.4.x/contribute/

Check the [project queue and contribution rules](contributions/reference/tooling.md#api-and-auth) first. The contributor grants AI consent separately from the publication handoff. For an existing MR, obtain prior consent from the contributors on the issue before adding AI-generated code. The user performs all posts and pushes.

1. Pick an issue from the ai queue (tags: "AI Initiative Sprint", "Novice Issues").
2. Assign to yourself; comment an estimated delivery, e.g. "ETD 1d".
3. "Create issue fork" in the issue sidebar; add the fork as a git remote in `web/modules/contrib/ai` and check out the issue branch.
4. Commit as `Issue #[number]: [description]`; Drupal coding standards (`vendor/bin/phpcs --standard=Drupal,DrupalPractice`).
5. Open MR against the issue's target branch with problem statement + test steps (screenshots for UI).
6. Credit is self-service: use the "Attribute your contribution" link drupalbot posts on the issue.

Community: Drupal Slack `#ai-initiative`, `#ai-contrib`; async contrib meeting Mondays 16:00 UTC in Slack (text-only).

## Contributions tracking

- Run scripts from the toolkit. Resolve DATA with `python3 scripts/contrib/data_dir.py` per [record storage](contributions/README.md#record-storage). Keep `$DATA/profile/`, sprint TODOs and records outside toolkit commits. Keep the schema, templates and references in the toolkit.
- `$DATA/contributions/` — per-sprint activity ledgers (`<year>-sprint-NN.md`, the source for hours reported to the initiative: Sprint h only; off-sprint and own-project work sits on its own `track:`), `history.md` (generated), `issues/<iid>/` working docs. Conventions: `contributions/README.md`.
- Commands (`.claude/commands/`): `/sprint-radar`, `/sprint-log`, `/sprint-hours` run those skills on Sonnet 5.6. The skill files cannot carry `model`: the Composer plugin rejects the key and drops the skill from `.agents/skills/`.
- Skills (`.claude/skills/`, Copilot adapters in `.github/prompts/`): `ai-sprint-radar` (triage → `SPRINT-NN-TODO.md`), `ai-contrib-review` (MR review method), `ai-contrib-build` (implement an issue or fix round: staged plan, reverse-mutated tests, CI parity, self-authored adversarial pass), `ai-contrib-log` (record activity + hours after posting), `ai-sprint-hours` (sprint hours per day in EST, read-only), `ai-sprint-retro` (close a sprint; proposes profile/radar changes for approval).
- Reviewer roster (which model/tool plays secondary, final-adversarial, second-audit, plan-review, cold-read; fallbacks; `reviewers.sh --driver` pairs the auditor with the model that is not driving; default driver by tier and round): `REVIEWERS.md`, overridable per machine in `REVIEWERS.local.md` (gitignored).
- Shared references for both skills: `contributions/reference/tooling.md` (drupalcode mechanics, CI parity, AI Compliance box and statement), `contributions/reference/invariants.md`.
- Scripts: `scripts/contrib/harvest.sh` (GitLab activity not yet logged), `scripts/contrib/refresh.sh` (generated blocks + `history.md`), `scripts/contrib/lookup.sh` (batched issue/MR state + related-MR join for triage: many refs, one call), `scripts/contrib/context.sh` (review/build context: issue + MRs + pipeline + notes, one call), `scripts/contrib/sprint.sh` (current sprint from the ledger dates and open issues for it and the next two, one call), `scripts/contrib/hours.sh` (sprint hours per local day from the ledger and note times; `--sprint NN`, `--tz`), `scripts/contrib/reviewers.sh` (resolve reviewer roles), `scripts/contrib/replay.py` (compare models on past MRs with known findings; private cases, [format and limits](contributions/reference/replay.md)), `scripts/contrib/draft_check.py` (citations, revisions, counts and form of a review draft before the confirmation pass), `scripts/contrib/coldread.sh` (the `cold-read` role: Opus 5.6 reads an exported copy of an MR head with read-only tools and keeps findings in ignored `evidence/local/cold-read.json` and writes `evidence/cold-read.summary.json` per [evidence collection](contributions/reference/evidence.md); `canary` and `selftest` check its isolation). A Stop hook in `.claude/settings.json` warns when unlogged activity exists.
- Evals for the sprint skills: `evals/` (`python3 evals/run.py --static` is free and runs in CI; `--cases '<skill>/*' --provider claude` runs a case in an isolated sandbox against isolated fixtures, with and without the skill). Conventions: `evals/README.md`. Run the artifact tier before merging changes to any skill.

## Note for agents

Get approval before changing Composer dependencies.

Push only when the user asks for it, only to a GitHub repository the user owns, and only where the local [push gate](scripts/contrib/push-gate.sh) allows it. As shipped, the gate blocks every destination. The user runs every other push, including all drupalcode pushes, in a separate terminal: give the exact command in a bash block. Verify the remote head after any push. Never bypass push hooks. Use your verified Drupal Git identity for contributions.
