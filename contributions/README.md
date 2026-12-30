# Contributions

Per-sprint activity ledgers for Drupal AI Initiative work, plus the off-sprint and own-project work done in the same weeks. Primary source for weekly hour reporting (the Sprint h column only, see Tracks); also feeds `history.md` (generated) and, through it, the `ai-sprint-radar` expertise profile.

## Record storage

Run helpers from the toolkit checkout. `python3 scripts/contrib/data_dir.py` prints the absolute records root, called `DATA` below. Scripts read `CONTRIB_DATA_DIR` first, then the ignored single-line file `.contrib-data-dir` in the toolkit root. Relative paths start at the toolkit. An invalid explicit path stops the command. There is no sibling search. With neither setting the root is the ignored `.contrib-data/` here. Stop hooks stay idle until a records workspace exists.

Choose one path. Run commands in the same shell from the toolkit root and stop on any error.

- **Local files only, no Copilot tracking:** `DATA=$(python3 scripts/contrib/data_dir.py --init)` creates the default directory if no override is set. No Git repository, account or prior ledger is required.
- **Existing private clone:** set `DATA` to its root, for example `DATA="$PWD/../my-contributions"`. Skip creation below. Ensure `contributions/` exists and compare its `.gitignore` with [the records ignore rules](../scripts/contrib/data.gitignore). Do not overwrite local rules.
- **New private repository:** choose an unused path outside the toolkit and run:

```bash
DATA="$PWD/../my-contributions"
mkdir -m 700 "$DATA"
git -C "$DATA" init -b main
mkdir "$DATA/contributions" "$DATA/profile"
cp scripts/contrib/data.gitignore "$DATA/.gitignore"
if [ ! -f .contrib-data/profile/expertise.md ]; then
  cp contributions/templates/expertise.example.md "$DATA/profile/expertise.md"
fi
```

### Migrate local records

**Only if moving from `.contrib-data/`.** Changing the pointer does not move
files. Pause activity hooks and other writers, back up the original directory
privately, and leave it in place. Before switching, confirm that
`python3 scripts/contrib/data_dir.py` still prints the toolkit's `.contrib-data`
and that `git -C "$DATA" rev-parse --show-toplevel` prints the intended
external private checkout. If you have a ledger, note the UTC totals from
`scripts/contrib/hours.sh --offline` and the sprint number.

Preview the copy with `rsync` from the toolkit root. Check the destination's
ignore rules first: the copy includes private run logs and local evidence.

```bash
rsync -rnv --exclude=.git --exclude=/.gitignore .contrib-data/ "${DATA:?Set DATA first}/"
```

Review any matching filenames in an existing checkout. Copy only missing
files, then use a checksum dry run to spot differing files. Resolve differences
by hand before switching. Neither command deletes files.

```bash
rsync -r --ignore-existing --exclude=.git --exclude=/.gitignore .contrib-data/ "${DATA:?Set DATA first}/"
rsync -rcnv --exclude=.git --exclude=/.gitignore .contrib-data/ "${DATA:?Set DATA first}/"
```

Check the ledgers, issue folders, `profile/` and `SPRINT-*-TODO.md` files.
Do not stage the whole copy. After connecting below, rerun
`scripts/contrib/hours.sh --offline --sprint NN` for the same sprint and
compare the totals before resuming work. If they differ, stop and check
both copies. To read the original again, move only the newly created
pointer aside and verify the resolved path. Keep the backup.

### Connect a private checkout

For either private checkout, set `DATA` to the checkout root in this shell.
It is not a resolver override. Create the ignored pointer once. If it already
exists, skip the subshell below and verify the current setting instead.

```bash
(set -C; : "${DATA:?Set DATA first}"; printf '%s\n' "$DATA" > .contrib-data-dir)
python3 scripts/contrib/data_dir.py
git -C "$DATA" rev-parse --show-toplevel
git -C "$DATA" check-ignore -v contributions/runs/example.json
```

The two paths must identify the same private checkout, and `check-ignore` must show a matching rule. If not, stop and check `CONTRIB_DATA_DIR`, the pointer and `.gitignore` before writing records. Install the [evidence pre-commit check](reference/evidence.md) in **both** repositories:

```bash
TOOLKIT=$PWD
python3 scripts/contrib/check_evidence.py --install
(cd "$DATA" && python3 "$TOOLKIT/scripts/contrib/check_evidence.py" --install)
```

These checks are separate from Copilot activity tracking and the [Codex pre-push gate](reference/codex.md#one-time-setup). If you use Codex, install and verify its gate after connecting the records and installing the modules.

Set `CONTRIB_USER` or fill in the GitLab username in `$DATA/profile/expertise.md` for personal harvests, note filtering and refresh. Use `$DATA/profile/own-projects.txt` for additional project names, one per line. An absent profile uses generic scoring. Keep approved personal retro changes alongside the private profile. The radar writes `$DATA/SPRINT-NN-TODO.md`. Create the first ledger using the schema below and the actual sprint dates. Hours and retros require a ledger. For a report without network requests, run `scripts/contrib/hours.sh --offline`. It groups entries by UTC ledger date. Public lookup and context commands can run without one.

Check changes with `git -C "$DATA" status --short` only when `$DATA/.git` exists. Commit reviewed records there separately. Keep raw captures, run logs, caches and live API recordings ignored and back them up securely. See [evidence collection](reference/evidence.md). Removing a file from a new commit leaves its previous history intact. Never publish the original checkout or the records repository as a clean toolkit export.

## Files

The table describes `$DATA/contributions/` except for the shared toolkit directories marked below.

| File | Owner | Purpose |
|---|---|---|
| `<year>-sprint-NN.md` | agent + human (generated blocks: script) | one ledger per sprint; every item worked on in that sprint, with dated activity |
| `pre-initiative.md` | agent + human | contributions to ecosystem projects before joining the initiative (Aug 2026); facts only, no hours |
| `history.md` | `scripts/contrib/refresh.sh` | GENERATED aggregates: domains, projects, roles, hours, maintainers — never edit |
| `issues/<iid>/` | human | working docs per issue (the folder was named `reviews/` until 2026-12-01; archived plans, research notes and captured evidence keep that name) — review (plan, claim ledger, manual-test report) and/or build (IMPL-PLAN, MR-TEXT), drafts, posted texts, scripts, [`findings.json`](reference/findings.md), and [sanitized evidence summaries](reference/evidence.md) only. Raw captures stay in ignored `evidence/local/` |
| `runs/<year>-sprint-NN/` | `scripts/contrib/runlog.py` (Stop hook) | GENERATED, gitignored, per machine: one JSON per live skill run — turns, tool-call counts, budget breach, interruptions, served model(s), effort, fallbacks, subagents, nominal API cost — and `items/<iid>-<session>.json` per review item worked in a session, skill run or not (toolkit work is not charged: a turn where at least 1 tool call in 10 touches `evals/` or the toolkit's own tests, and what follows until an item is named again); no commands or prompt text. `runlog.sh --sprint NN [--by-item | --by-model | --by-round | --drivers]` summarizes for the retro (`--by-round`: cost of first reviews, re-reviews and work after a post; a round ends in the turn that saves `posted-<n>.md`, and its number comes from `-round<N>.md` files and `findings.json`); the Stop hook warns once when a review item ran below `high` effort, changed model or fell back |
| Toolkit `contributions/reference/` | human | shared by the review and build skills: `tooling.md` (drupalcode mechanics, CI parity, AI Compliance box and statement), `invariants.md` (checklists by MR type), `findings.md` (what happened to each finding), `local-models.md` (LM Studio models, roster seats, delegation boundaries) |
| Toolkit `contributions/templates/` | human | review and build scaffolding |

Skill evals (regression suite for the five sprint skills, synthetic sprint fixtures): `evals/README.md`.

Sprint dates: dev sprints are label-only (`<year>SprintNN`, the year the sprint starts in; the numbering runs on: `2026Sprint24` → `2027Sprint25`); no milestones exist. Two weeks, Monday start, but not always: Sprints 19 (2026-09-21 → 2026-10-18) and 24 (2026-12-14 → 2027-01-10) ran four. Check the length in the `AI Inside: Sprint NN` issue of `ai_initiative` before opening the next ledger. Record the window in each ledger header; the header is authoritative, and the radar takes the current sprint from it. A new sprint starts the day after the previous header's end. `contrib.py` and `runlog.py` count 14-day sprints from the newest header, and fall back to `SPRINT1_START` (2026-01-12) only when no header precedes the date.

Dates everywhere are the **UTC day** of the GitLab event (what the events feed reports); evening US work often lands on the next UTC day.

## Copilot setup

### 1. Choose where to start Copilot

[Install Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli)
on the host. Check `copilot --version` and `python3 --version` (3.11+).
Run `copilot login` if needed. Neither DDEV nor a records checkout is required
for skill discovery. For live DrupalCode work, also [set up GitLab access](../ONBOARDING.md#sign-in-to-drupal-gitlab).

| Folder opened in Copilot | What setup installs |
|---|---|
| Toolkit checkout | Only `ai-contrib-plan`. Copilot discovers the six canonical skills directly. |
| Dedicated parent containing the toolkit and optionally a private records checkout | Seven adapters in the parent's `.github/skills/`. Use `--parent`. Do not target your home or a shared projects folder. |

### 2. Install from the toolkit root

Run **one** of these sequences. Preview before installing. `--verify` checks
files without writing; it does not check client discovery or trust.

**Standalone, skills only:**

```bash
python3 scripts/contrib/setup_copilot.py --dry-run
python3 scripts/contrib/setup_copilot.py
python3 scripts/contrib/setup_copilot.py --verify
```

**Parent workspace with optional tracking:** first [connect private records](#record-storage).
For skills only, omit `--tracking` from all three commands.

```bash
python3 scripts/contrib/setup_copilot.py --parent --tracking --dry-run
python3 scripts/contrib/setup_copilot.py --parent --tracking
python3 scripts/contrib/setup_copilot.py --parent --tracking --verify
```

Both layouts support these options. Repeat the same flags for preview,
installation and verification:

- `--tracking` (POSIX, Bash and Python `fcntl`) adds `.github/hooks/drupal-activity.json` in the selected
  workspace. First [configure external private records](#record-storage)
  and check `python3 scripts/contrib/data_dir.py`. A persistent `.contrib-data-dir`
  is required. If set, `CONTRIB_DATA_DIR` must resolve to that same location.
  The ignored in-tree default is not a tracking destination. Setup never
  creates or edits records.
- `--reviewers` copies the [example roster](../.github/copilot-templates/reviewers.md)
  to the toolkit's ignored `REVIEWERS.local.md`, which affects all clients
  using this checkout. If you already have overrides, compare and merge by
  hand instead. Run `python3 scripts/contrib/reviewers.py --available client`
  only with another model available; otherwise use `--available ''`.
  An unresolved role is a coverage gap, not an installation error. Give
  each reviewer a fresh session with the role brief and evidence. Record
  the actual model ID and verdict; keep missing required reviews in draft.

Setup checks all selected destinations before creating files. Identical
files are left alone; conflicts and linked destinations stop installation.
Review differences manually after toolkit updates. Neither preview nor
verification writes configuration. No global settings, prompts, Claude
hooks or `AGENTS.md` files are changed. Parent files are outside toolkit Git.

### 3. Verify from the folder you open

1. Stay in the toolkit for standalone use, or run `cd ..` for the parent
   layout. Run `copilot skill list`. Look for `ai-contrib-plan`, `ai-contrib-build`,
   `ai-contrib-review`, `ai-contrib-log`, `ai-sprint-radar`, `ai-sprint-hours`
   and `ai-sprint-retro`. Other skills may appear too.
2. Start a fresh `copilot` session there after reviewing the workspace and
   its hooks. Trust only folders you control. In a parent session, ask
   Copilot to read the toolkit's `AGENTS.md` and `.github/copilot-instructions.md`;
   the parent does not automatically inherit nested instructions.
3. With tracking enabled, check `/env` for the [four activity events](#copilot-run-records).
   With an existing ledger, try `/ai-sprint-hours --offline`. Compare the UTC
   totals with `scripts/contrib/hours.sh --offline` from the toolkit. After the
   turn ends, check `python3 scripts/contrib/runlog.py summarize --sprint NN`
   using the sprint number covering today, not necessarily the one reported.

**No ledger yet?** Stop after discovery and hook checks. `no ledger for sprint`
means the report has no input. Check the resolved directory before creating
`$DATA/contributions/<year>-sprint-NN.md`. Use the [ledger schema](#ledger-schema)
through `## Items` with the actual sprint dates; don't copy the example item.

**Missing skills?** Check which folder you opened and rerun `--verify` from
the toolkit with the original flags. Six skills without `ai-contrib-plan`
can mean you're seeing only the canonical skills. As a fallback, open the
matching `.github/prompts/<name>.prompt.md` in the toolkit. Reading a prompt
file alone does not activate tracking.

## Copilot run records

[Setup with `--tracking`](#copilot-setup) registers `userPromptSubmitted`,
`postToolUse`, `postToolUseFailure` and `agentStop` for `scripts/contrib/copilot_runlog.py`.
For an older three-event installation, move the old `drupal-activity.json`
outside `.github/hooks/` after reviewing any customizations, then rerun setup
with the same flags. Setup never overwrites an existing hook.
If records become unavailable, the hook warns and skips the event without
blocking the session.

The first named Drupal skill per user turn owns that turn. A leading slash
command or a successful `skill` tool call starts tracking. The hook counts
successful and failed main-agent tool calls from activation, including the
activating skill call. Failed skill calls cannot start tracking.
It records only metadata, not prompt text, tool arguments, results or raw
session IDs. Pending counters stay in `$DATA/contributions/runs/.copilot/`;
the next prompt discards an unfinished turn. A normal stop writes one
`client=copilot` record in the sprint covering the UTC start date.

Copilot uses the same activity filter as Claude and Codex. Fixture-only
turns are excluded. Retros can run evals; other turns referencing evals
count as live only when they touch a real issue and fewer than 25% of
their tool calls reference evals.

Use `python3 scripts/contrib/runlog.py summarize --sprint NN` from the toolkit.
Copilot counts are **lower bounds** (`count_coverage=lower_bound`), not
whole-task totals. A plain follow-up such as "approved, continue" is not
tracked. To count a continuation, repeat the slash command with the
issue reference and the checkpoint to resume. Earlier installs may also omit
failed calls. Copilot turns are user turns, not model replies. Token usage, model, effort,
interruptions, fallbacks, subagent usage and cost are unavailable (`-`).
This does not import transcripts, update ledgers, assign hours or post activity.

## Ledger schema

```markdown
# 2026Sprint17 — 2026-08-24 → 2026-09-06

Window from the label cadence (README). Contributor: <user>.

<!-- generated:weekly refreshed=YYYY-MM-DD -->
| Week of | Items | Posts | Pushes | Sprint h | Off-sprint h | Other h |
|---|---|---|---|---|---|---|
<!-- /generated -->

## Items

### [project #iid](https://git.drupalcode.org/project/<project>/-/issues/<iid>) — title
<!-- generated:facts refreshed=YYYY-MM-DD -->
- outcome: <merged|fixed|postponed|closed|rtbc|needsReview|needsWork|active>
- issue: <state> [<closed date>] · state::<x> · category::<x> · priority::<x> [· milestone <x>] · author <user>
- mr: !<iid> <state> [<merged date> by <user>] → <target>   (or: none)
- labels: <sprint labels> · <lane>
- our notes: <n> (<posts> posts, rest drupalbot commands)
<!-- /generated -->
- role: <roles>
- domains: `<slug>`, `<slug>`
- track: <sprint|initiative|other>
- credit: [ ] attributed
- continued-from: — · continues-in: —

#### Activity
- YYYY-MM-DD · 2.5h · What was done. Notes 123, 456. Push `branch` ×2. Opened !12.
- learned: one line, only when there is one.

## Sprint notes
```

Rules:

- **One entry per item per sprint.** Only that sprint's activity lines. Link across sprints with `continued-from` / `continues-in` (`2026-sprint-16.md#<anchor>`).
- **Generated blocks** (`<!-- generated:… -->` … `<!-- /generated -->`) are rewritten by `refresh.sh` (default: every sprint ledger + the pre-initiative MR list + `history.md`); everything else is never touched by scripts. A new entry may use the empty one-liner `<!-- generated:facts --><!-- /generated -->`; refresh expands it.
- **Activity line** = `- <date> · <hours>h · <text>` — parsed for the weekly table. Hours: `2.5h`, `~2.5h` (estimate), `?h` (not yet filled; refresh lists these). Evidence at the end of the line, exact forms: `Notes 123, 456.` (or `Note 123.`), `Push \`branch\` ×2.`, `Opened #9100001.` / `Opened !71001.`. Only `Opened !N` counts an MR as recorded — a bare `!N` in prose does not. Posts in the weekly table = note ids + Opened refs.
- **Outcome** (generated): `merged` if the MR merged; else `fixed` / `postponed` from the state label; else `closed` if the issue is closed; else `rtbc` / `needsReview` / `needsWork` from the state label; else `active`. Terminal = merged, fixed, postponed, closed — the radar's "In flight" and the retro's carry-over use this line.
- **Heading anchor** is derived from the `[project #iid]` link; keep that exact form.
- **Hours** are self-reported. `ai-contrib-log` asks once per new activity line.
- **Track** decides which column an item's hours land in; see Tracks below. Set once when the entry is created and kept for that sprint's entry; `refresh.sh` prints `track check:` when the live labels disagree and never rewrites the line.

## Tracks

Only hours on items labelled for the current sprint or an earlier one are added to the sprint total and reported to the initiative (decided 2026-09-22). The other tracks are kept so every hour is logged in one place.

| Track | When | Weekly column | Reported |
|---|---|---|---|
| `sprint` | the issue carries a `<year>SprintNN` label with NN ≤ this ledger's sprint (carry-overs count) | Sprint h | yes |
| `initiative` | ecosystem work with no such label: an unlabelled issue, a later sprint's label only, a review someone asked for in Slack | Off-sprint h | no |
| `other` | our own projects outside the initiative (below) | Other h | no |

- `harvest.sh` suggests a track per item from its labels at harvest time (`track` in `--json`); `ai-contrib-log` writes it and the user confirms it with the hours.
- The recorded track wins over later label changes: a retag after the sprint does not move hours already reported. `refresh.sh` flags the disagreement so a retag during the sprint can be picked up by hand.
- An entry without a `track:` line predates the field (Sprints 17 and 18) and counts as `sprint`, so totals already reported stay unchanged.
- `history.md` splits hours per week the same way; its per-project hours and the domain evidence count every track.

Own projects outside the initiative (track `other`) come from the private project list above.

## Vocabularies

Tracks: `sprint`, `initiative`, `other`.

Roles: `review`, `manual-test`, `author-mr` (our MR), `author-issue`, `design-comment`, `push-fix` (commits on someone else's MR), `triage`, `tooling`, `meeting` (attended an initiative call; log every sprint's review and planning calls on the ai_initiative meeting issue, track `sprint`, domains `—`).

Outcomes (generated; mapping above): `merged`, `fixed`, `postponed`, `closed`, `rtbc`, `needsReview`, `needsWork`, `active`.

Domains (dotted slugs; add here first, then use):

```
mcp.transport  mcp.auth  mcp.tools  mcp.sdk
tool.api
ai.tools  ai.providers  ai.streaming  ai.prompts  ai.agents  ai.evals
ai_context.ccc  ai_context.migration  ai_context.config-import
drupal.config  drupal.kernel-tests  drupal.di  drupal.update-path  drupal.ckeditor  drupal.performance  drupal.cache  drupal.escaping  drupal.multilingual  drupal.access  drupal.content-moderation  drupal.database  drupal.revisions
testing.mutation  testing.manual  testing.e2e-browser  testing.bats  testing.adversarial  testing.harness
accessibility.wcag
tooling.installer  tooling.ci  tooling.agent-skills
```

## Scope (what gets harvested)

An event is in scope when either holds:

1. Project is in the ecosystem allowlist: `ai`, `ai_*`, `mcp_server`, `mcp_server_*`, `tool`, `tool_belt`, `agent_access`, `canvas`, `one_line_installer`, `ai_initiative`, `ai_best_practices`.
   Own projects extend this list and are harvested and logged as track `other` (see Tracks).
2. The issue carries a `<year>SprintNN` or `ai::*` label.

Out-of-scope activity is listed by `harvest.sh` as skipped and never logged. Projects that match rule 2 but not rule 1 are proposed for the allowlist at retro.

## Evidence sources

- `users/<id>/events` (public): comments, opens, pushes, joins — timestamps and note ids. Comments and lifecycle events on an MR are mapped to its issue by the fork-branch prefix or `Issue #N` in the MR title; unmappable ones are reported under the MR.
- Issue / MR endpoints (public): state, labels, `closed_at`, `merged_at`, `merged_by`, target branch.
- Note bodies: need `glab` auth (anonymous returns 401). With auth, `harvest` flags an extra note on an already-logged day (drupalbot `/do:` commands excluded); without it, a logged item-day counts as fully logged.
- Tooling: `python3` ≥ 3.11, `curl`-free (urllib), `glab` optional. Tests: `python3 scripts/contrib/test_contrib.py`.
- drupal.org issue credit is not queryable mid-migration — the `credit:` checkbox is manual (drupalbot's "Attribute your contribution" link on each issue).

### Recovering an interrupted refresh

On macOS, starting `glab` with `fork()` after a network request can crash the
Python child before `glab` starts. The helpers use spawn-compatible arguments
and keep inherited file descriptors out of `glab`. No proxy changes are needed.
If a `glab` child dies by signal or times out, the command stops rather than
retrying for every issue. Earlier ledgers may already have been refreshed.
Check `glab auth status --hostname git.drupalcode.org`, then rerun for the
affected ledger from the toolkit, for example:

```bash
scripts/contrib/refresh.sh contributions/2026-sprint-24.md
```

The path is relative to the configured records root. Without a ledger argument,
refresh processes every sprint. Both forms also regenerate the pre-initiative
MR list and history.
