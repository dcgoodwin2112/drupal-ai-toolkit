---
name: ai-sprint-retro
description: "Close out a Drupal AI initiative sprint. Loads when the user invokes it by name (ai-sprint-retro), asks to close or retro the sprint, or when ai-sprint-radar detects a sprint rollover. Refreshes every ledger item's outcome from GitLab, writes sprint totals, regenerates contributions/history.md, then proposes approval-gated diffs to the ai-sprint-radar expertise profile (domain weights, checkout table, scope allowlist, vocabulary) and to the radar procedure when the ecosystem has drifted. Creates the next sprint ledger with carry-over stubs, then reviews how the skills ran live (run records from scripts/contrib/runlog.sh) and proposes at most three eval-verified skill changes for approval. Read-only against GitLab."
---

# AI sprint retro

Run commands from the toolkit. Before opening records, resolve `DATA` once with `python3 scripts/contrib/data_dir.py --init` and use its printed path throughout. Stop on errors. In an eval sandbox DATA is the sandbox root. Keep the schema, templates, references, skills and module checkouts in the toolkit. Only a separate private Git checkout at DATA may receive record commits. Never stage records in the toolkit.

Evidence in, profile changes out — but every change to `expertise.md`, `contributions/README.md`, or the radar's `SKILL.md` is a proposed diff the user approves. Facts (`history.md`, generated blocks) are regenerated without asking.

Keep personal scores, project lists and history in `$DATA/profile/`. With no profile yet, propose creating one. Keep private examples, identifiers, quotes and per-item metrics out of shared skill edits and `evals/changelog.md`. Use synthetic cases there.

## Procedure

### 1. Refresh facts

`scripts/contrib/refresh.sh` (defaults to every sprint ledger + pre-initiative + history). Report outcome changes (e.g. rtbc → merged), the `hours missing` lines, and any `track check:` lines it prints (a label change during the sprint may move an item between `sprint` and `initiative`; the user decides, the recorded track stands otherwise). Ask for the missing hours now — the Sprint h total is the number reported to the initiative.

### 2. Sprint totals

Append to the closing ledger's `## Sprint notes`:

- items by role (from `history.md` "Roles per sprint"), hours per week and total by track: **Sprint h is the reported total**; Off-sprint h and Other h follow on the same line, labelled as not reported (README "Tracks")
- agent effort per item from `scripts/contrib/runlog.sh --sprint <NN> --by-item` (runs · turns · tool calls · tokens · wall-clock span; records are per machine and gitignored, so this line is written once by the machine running the retro), one line per item next to its hours; unattributed runs by skill on a last line. `--drivers` instead prints, per review item, the served driver model, effort, fresh-pass subagent models, fallbacks and nominal API cost (skill run or not) — the evidence for any roster proposal about which model drives. Hours stay the operator's own time — the span includes walk-away gaps
- outcomes: merged / rtbc awaiting merge / needsWork awaiting author / our MRs awaiting review
- carried into next sprint: every item whose outcome is non-terminal
- credit checklist: terminal items still showing `credit: [ ] attributed` — remind the user to self-attribute via drupalbot's link

### 3. Profile diff (approval required)

Compare `$DATA/contributions/history.md` with `$DATA/profile/expertise.md` and present one table:

| Change | Current | Evidence | Proposal |
|---|---|---|---|

Sources of proposals:

- **Domain weights**: derived weight in `history.md` differs from the weight implied by the expertise domain list (core domain = 3–4, general = 1–2, absent = 0). Propose adding a domain bullet when a slug has ≥2 sprint items and no bullet; propose promoting when derived ≥ 3.
- **Checkout table**: projects with ≥2 ledger items and no row, or any project that now has a source checkout under `web/modules/contrib/` → propose a row (branch from `git -C web/modules/contrib/<name> branch --show-current`; composer source installs sit detached on the locked commit — record the dev line, e.g. `1.x`).
- **Scope allowlist**: projects that reached the ledger via the label rule but are not allowlisted (`harvest.sh --json` `skipped` is the inverse list; check ledger headings against README).
- **Vocabulary**: backticked or repeated technical terms in this sprint's activity lines that match no domain slug, seen ≥2 times → propose a slug.
- **Role mix**: report the review : author ratio. Policy (2026-09): neutral with a slight tilt to reviews — initiative planners prioritize MRs needing review over new work. Flag only if reviews fall below half of items.

### 3b. Skill review (proposals, same approval)

Live evidence in, at most three eval-verified skill changes out. This step only collects and proposes; the approved hypotheses run in step 7.

1. **Collect** (3 calls): `scripts/contrib/runlog.sh --sprint <NN>` (scans this machine's Claude Code transcripts since the sprint start, then prints one row per live skill run and one per skill: live median turns vs the eval baseline, budget breaches, interruptions). Report the record and in-progress counts; say "0 run records" loudly when there are none (hook missing on this machine, or no skill ran). Then `python3 scripts/contrib/findings.py pending`: set state, evidence and `checked` in the listed `findings.json` files with one script ([format](../../../contributions/reference/findings.md)), leave unclear ones `open`, and chain `python3 scripts/contrib/findings.py check && python3 scripts/contrib/findings.py summary`. Issues left over wait for the next retro.
2. **Table**: one row per skill: live median turns vs eval median · breaches · interruptions. A skill with none is "no finding". For `ai-contrib-review`, also read the pass rows of `findings.py summary` (all sprints). A row with `gaps`, or `pending` with a `missing` line, backs no removal: name the gap instead. A pass that found nothing on its own may still have confirmed or corrected findings, so show `duplicate` and `corrected` beside `found`:
   - an optional role in `REVIEWERS.md`: confirmed / received; zero confirmed over ≥ 3 runs → propose removing it;
   - `cold-read`: received / confirmed / contributed, plus nominal cost from `evidence/cold-read.summary.json` (legacy `evidence/cold-read.json` only for older rounds). Use aggregate counts only and keep private logs and captures out of proposals and fixtures; zero contributed over ≥ 5 runs → propose removing it; under one run in five contributing → raise it for discussion;
   - `second-audit`: runs / received / changed on Full tier; no finding changed over ≥ 3 Full-tier reviews → propose removing it;
   - driver default: rounds whose two `Driver:` ids match / rounds (`PLAN.md` header, first line of a delta round's notes), split Small-and-delta vs Medium-and-Full, beside the served ids from `runlog.sh --drivers`; backs no proposal by itself (`REVIEWERS.md` "Driver").
3. **Hypotheses** (≤ 3; accuracy before efficiency): change (a skill sentence / a new case with graders / a ceiling), targeted case(s) and arms, expected result, estimated cost. An interruption may back a behavioral change; a breach alone backs only an efficiency change (ceiling or budget text). Present them in the same message as the profile diff, as a second table `| Hypothesis | Evidence | Change | Case | Expected |`, for the same approval.

### Call budget

≤ 35 tool calls for the whole retro: ≤ 20 for steps 1–6 and ≤ 15 for step 7 (listed in its reference). Steps 1–6: one `scripts/contrib/refresh.sh`, one `git -C "$DATA" diff --stat` of the regenerated files if DATA has its own .git, one read each of the closing ledger, `history.md`, `expertise.md`, and `contributions/README.md`, one `scripts/contrib/harvest.sh --json` for the allowlist check, **one** `grep -n -E '<term1>|<term2>|…' "$DATA/contributions/<year>-sprint-<NN>.md"` for the vocabulary scan, the step-3b collection calls, and for step 4: `scripts/contrib/lookup.sh <project>#<meta> …` for every META in `expertise.md` (state; a `missing` line is reported as "not served here", never re-fetched with curl), `scripts/contrib/sprint.sh --baseline <NN>` (next sprint label exists?), and `scripts/contrib/sprint.sh --labels <NN>` (the whole group scan in one call: `issues`/`label`/`project` rows — lane and state label counts, open issues per project — so **never a `curl` of `groups/project/issues`**, no page loops, no compound `A=… | for …` lines); `git -C web/modules/contrib/<name> branch --show-current` only for a project the checkout table lacks; then the edits. **Every script runs once and its output is final** (no re-run with other flags, no second scan, no `ls` of the tree), and every file is read once. Script usage here and in `contributions/README.md` is complete: no `--help`, no reading script sources, no ad hoc API scripts; after the refresh every fact is in `history.md` and the ledger.

### 4. Ecosystem drift check

Run and report (queries in the radar's `reference/queries.md`):

- roadmap META iids in `expertise.md` still open? If closed, run the discovery query and propose replacements.
- sprint label pattern: does the label `sprint.sh --baseline <NN>` prints for NN+1 have issues (`group` ≥ 1)? The numbering runs on across years (`2026Sprint24` → `2027Sprint25`). If it has none, look for the label the planning issue names and propose a fix to `sprint_label` in `contrib.py`.
- lane labels: any `ai::*` label in the `sprint.sh --labels <NN>` output not in `queries.md` "Label taxonomy" → propose adding.
- projects with ≥5 open current-sprint issues (`project` rows of the same output) that the profile does not mention → list as "ecosystem projects to consider"; no automatic change.

### 5. Apply and record

On approval: apply the edits, then append to `$DATA/profile/changelog.md`:

```
## Sprint <NN> retro (<date>)
- <change> — evidence: <item(s) / count>
```

Rejected proposals are not recorded.

### 6. Open the next sprint

Create `$DATA/contributions/<year>-sprint-<NN+1>.md` (header per `contributions/README.md` "Ledger schema"; reuse the file if `ai-contrib-log` already created it) with a stub entry per carried item (outcome not in merged/fixed/postponed/closed): heading, empty facts block, roles/domains copied, `continued-from: <year>-sprint-<NN>.md#<anchor>` (the closing ledger's file name), and an empty `#### Activity`. Set `continues-in` on the old entries. Run `refresh.sh` once more. Snapshots: `ddev snapshot --list`, then for every item whose outcome is terminal read the `Snapshots:` line of its `issues/<iid>/PLAN.md` and, on approval, remove those snapshots' files under `.ddev/db_snapshots/` (ddev has no per-name delete; `--cleanup` removes everything and is never used); non-terminal items keep theirs for the delta round. Then step 7, then suggest running `ai-sprint-radar` (skill edits land before the new sprint's TODO is built).

### 7. Skill changes (on approval)

Only after the user approves hypotheses from step 3b: read [reference/apply-changes.md](reference/apply-changes.md) and follow it (one transaction per hypothesis, quick gate, record in `evals/changelog.md`). Caps: ≤ 3 hypotheses, ≤ $8 nominal, ≤ 15 tool calls for this step.

## Rules

- Never commit; the user reviews the diff.
- Never post to GitLab.
- `history.md` is authoritative for counts; do not hand-edit it.
