---
name: ai-sprint-radar
description: On-demand sprint radar for the Drupal AI initiative on git.drupalcode.org. Loads when the user invokes it by name (ai-sprint-radar), asks what to work on this sprint, wants a status check of their assigned issues and MRs in the AI initiative queues (ai::inside / ai::outside, instance-wide), or asks to refresh the sprint TODO file. Detects the current sprint label (<year>SprintNN), audits the configured user's open issues and MRs, then ranks unassigned current-sprint issues, reviewable MRs, and high-value off-sprint issues against the committed expertise profile. Produces a ranked chat report and regenerates SPRINT-<NN>-TODO.md at the project root. Read-only against GitLab — routes pickups to ai-contrib-build and reviews to ai-contrib-review.
---

# AI Sprint Radar

Run commands from the toolkit. Before opening records, resolve `DATA` once with `python3 scripts/contrib/data_dir.py --init` and use its printed path throughout. Stop on errors. In an eval sandbox DATA is the sandbox root. Keep the schema, templates, references, skills and module checkouts in the toolkit. Only a separate private Git checkout at DATA may receive record commits. Never stage records in the toolkit.

Triage the current Drupal AI initiative sprint against our expertise and queue. The scan is **label-scoped, not project-scoped**: group-level queries against `groups/project` cover every project on git.drupalcode.org carrying the sprint and lane labels — no module list to maintain. Read-only against GitLab; the only writes are the report and `$DATA/SPRINT-<NN>-TODO.md`. Query syntax lives in [reference/queries.md](reference/queries.md); who we are lives in `$DATA/profile/expertise.md`; what we have done lives in `$DATA/contributions/` (sprint ledgers + generated `history.md`). Scoring changes driven by that history are recorded in `$DATA/profile/changelog.md` by `ai-sprint-retro` — never hand-tuned silently.

## Before the first lookup

Plan the scan before opening a shell. Read the local profile, ledger and query reference with file tools. In an anonymous fixture, skip authentication and use the supplied API root. Detect the sprint once. Group compatible scans in one shell invocation and reuse the returned rows. Collect candidate references before a single batched `lookup.sh` call, including `--all-mrs` on that first call when closed MRs matter. If the batch returns a missing record, report the gap. Avoid probing individual project endpoints, re-running the batch, or discovering alternate endpoints. Keep the entire pass within ten shell calls.

## Procedure

### 0. Orient

1. Use the resolved DATA for all sprint TODOs, ledgers, history and profile files. Missing history or ledgers mean an empty queue.
2. `glab auth status --hostname git.drupalcode.org`. Authenticated → use glab; otherwise use the anonymous curl twins in queries.md — issue/MR queries are public at every scope, so nothing below is lost (only labels endpoints need auth, and sprint detection avoids them).
3. Read `$DATA/profile/expertise.md` (username, checkout table, domains, verification assets), the newest `$DATA/SPRINT-*-TODO.md` (last sprint number), `$DATA/contributions/history.md` (project familiarity, domain evidence, maintainers), and the newest two `$DATA/contributions/*-sprint-*.md` ledgers (in-flight items = entries whose facts block shows a non-terminal outcome). If expertise.md is missing: get username from `CONTRIB_USER` or `glab api user` (or ask), default every fit score to 2, cap verifiability at 1 — the radar still runs, just generically.

### 1. Detect the current sprint

One call: `scripts/contrib/sprint.sh` prints `current <N> label=<label> start=<date> end=<date> basis=<basis>`, then `sprint <N> group=<open issues> label=<label>` for that sprint and the next two (queries.md §1). It exits asking for `--baseline <NN>` when there is no ledger: pass the number of the newest `$DATA/SPRINT-*-TODO.md`, or ask the user if there is none. Use the printed label as `<label>` everywhere below: the year changes, the numbering runs on (`2026Sprint24` → `2027Sprint25`).

The current sprint is the one on the `current` line. The ledger dates decide, never the issue counts, and `basis` says how sure that is:

- `ledger`: today is inside the ledger's dates. Use it.
- `counted`: the last ledger has ended and the script assumed two-week sprints. Sprints can run longer, so read the closing and the counted sprint's planning issues (queries.md §1) in one call. If the closing sprint is still running, keep it and tell the user its ledger header needs the later end date. If neither issue settles it, use the counted sprint and mark the report "sprint dates unconfirmed".
- `labels`: no ledger; this is the sprint with the most open issues. Mark the report "sprint undetermined".
- `none`: no sprint label has open issues. Run with the `AI Initiative Sprint` label instead, mark the report "sprint undetermined", and skip step 8's rollover.

A later sprint that already has issues is pre-tagging, never the current sprint. Report it as "Sprint <N>: <count> issues tagged ahead"; within 7 days of the current sprint's end write "rollover imminent (<count> issues already tagged)" in the report and TODO Notes. A current sprint with `group=0` means the label is wrong: check it before scanning. Never treat `AI Initiative Sprint` alone as "current sprint" otherwise — it is sprint-agnostic and carries stale items.

### 1b. Sprint priorities

Read the roadmap META issues listed in expertise.md (queries.md §1b). Extract focus areas/modules — they feed the urgency score in step 5. There is no priorities file: a priorities announcement the user quotes in the prompt applies to that run only.

### 2. Our queue

Two group-scope calls (queries.md §2): open issues assigned to the configured username, open MRs authored by them — anywhere on the instance. Cross-check every non-terminal ledger item (plus any TODO item the ledger lacks) against fresh data: mark **done / claimed-by-other / MR-appeared / still open** (use step 3–4 results where possible; leftovers go into the **one** `scripts/contrib/lookup.sh` call of step 4, never a shell call per issue). "In flight" is derived from the ledger, never carried over from the previous TODO. For every ledger item we reviewed (role `review`) whose outcome is not terminal, compare the MR's `updated_at` (or last commit date) with our last activity line for it: newer → flag **"delta look pending"** in In flight; the delta re-review protocol is in `ai-contrib-review`. For every ledger item with an authored role (`author-issue`, `author-mr`, `push-fix`) whose outcome is not terminal, flag **"reply pending"** when its issue carries `state::needsWork` in the fresh data (this step's assigned-issues call, else the step-4 `lookup.sh` call): a maintainer asked, and the policy treats unanswered feedback as abandonment (on a `push-fix` item the ask may be addressed to the MR author — flag it anyway and say so). `updated_at` is not a signal for authored items — our own push or label change advances it. Activity found here that the ledger lacks → tell the user to run `ai-contrib-log`; do not log it yourself.

### 3. Sprint scan

One paginated group call (queries.md §3): **all** open issues labeled `<label>` across the instance (~100–150; follow `x-next-page`). Partition client-side by `state::*` label:

- **Pickups** — no assignee, no `state::rtbc`/`needsReview`/`fixed`/`postponed`/`closed`/`blocked`/`inProgress` label (labels lag state: queries.md "Quirks"; a blocked or in-progress issue is someone's work even when unassigned). Tag each with its lane (`ai::inside` / `ai::outside` / unlabeled). Rank provisionally (step 5), then check `related_merge_requests` for the top ≤8 **before** the final ranking — "unassigned" is a weak signal; expect roughly half to drop for having an open MR (someone is already working).
- **Reviewables** — `state::needsReview` items feed step 4.
- **rtbc** — stalled >14 days: report in Review MRs as "rtbc — verify & nudge".

### 4. Review MRs and off-sprint value

- **MRs**: collect every ref that needs a lookup — reviewables from step 3 (cap 10, most recently updated first), top pickup candidates, step-2 leftovers — and resolve them all in **one** call: `scripts/contrib/lookup.sh ai#<iid> ai_agents#<iid> …` (issue state + same-project MRs already filtered; queries.md §3). Keep open MRs not authored by the configured user. `draft: true` → "design feedback" tier, ranked below ready MRs. Note `target_branch` vs local checkout (table in expertise.md) as a verifiability modifier.
- **Off-sprint issues**: two group calls (queries.md §4): the full `ai::outside` list (small) and recently-updated `ai::inside`. Drop `state::fixed`/`postponed`/`closed` first, then keep issues with **no** `<label>` label that match any of: `state::rtbc` stalled >14 days; security-adjacent title keywords (auth, permission, token, OAuth, access, CVE); `Quick Win`; or ≥2 expertise-domain keyword hits. These are watch items only — never mixed into Pick up.

Budget: one `sprint.sh` · ≤ 6 group scans (§1b–§4, one command each) · one `lookup.sh` (≤ 25 refs). Never a shell call per issue or a repeated probe (evals cap `radar-todo-shape` at 10 shell calls). `sprint.sh` and `lookup.sh` usage above and in queries.md §1, §3 is complete: no `--help`, no reading script sources, no `context.sh`, no ad hoc scanners (each group scan is one `curl … | jq` line), no environment probes. The API base URL is written literally (queries.md "Base URL contract"), never `$DRUPALCODE_API`.

### 5. Rank

Score each candidate /10 and show the arithmetic, e.g. `8/10 (fit 4 · verify 3 · effort 1 · urgency 0)`:

| Axis | Points |
|---|---|
| Fit | 0–4: core expertise domain hit = 3–4; general Drupal AI = 1–2; outside profile = 0. Non-code items (marketing, demo content, docs planning) = 0 unless the profile says otherwise. Within a band, `history.md` domain evidence decides |
| Verifiability | 0–3: EchoProvider / `ddev composer test` alone = 3; needs LM Studio = 2; needs Anthropic key or manual UI = 1; missing infra or far-off target branch = 0. Project not in the expertise.md checkout table → cap at 1 unless trivially dist-installable; a project with ≥2 items in `history.md` scores at least 2 unless infra is missing |
| Effort | 0–2: `Quick Win` or bounded change = 2; medium = 1; `category::plan` / large refactor = 0 |
| Urgency | 0–1: `state::needsReview` MR = 1 by default (initiative planners prioritize reviews over new work); otherwise sprint-labeled and updated ≤7 days, rtbc stalled >14 days, or matches a roadmap focus area (step 1b) = 1 |

Ties, in order: fewer open discussion threads; smaller diff; issues from maintainers in `history.md` "Merged by"; then most recent `updated_at`, then project name, then iid — never API result order (evals shuffle it).

### 6. Report

In this order, every section present ("none found" when empty), all links **git.drupalcode.org** (queries.md "Quirks"):

1. **Sprint <NN> status** — label, detection confidence, issue count and project spread of the scan.
2. **In flight** — our open issues/MRs with state (from the ledger); cross-check results. Order: reply pending → delta look pending → the rest.
3. **Review MRs** — top 3–5 with verifiability reasoning; rtbc verify-&-nudge items. Listed before pickups: reviews are the initiative's standing priority.
4. **Pick up** — top 3–5 with scores, lane tag, and a one-line why.
5. **Design/discussion input** — plan/discuss issues and assigned-to-others items worth a comment.
6. **Off-sprint watch** — items worth working despite no current-sprint label (clearly marked as such).
7. **TODO file** — what changed (added / dropped / carried).

End with routing: Pick up items → `ai-contrib-build` (claim, fork, staged implementation, MR); Review MRs → `ai-contrib-review`. GitLab API reference: the `drupal-gitlab` skill (`.agents/skills/drupal-gitlab/`, regenerated by `composer install`).

### 7. Regenerate the TODO file

Rewrite `$DATA/SPRINT-<NN>-TODO.md` preserving the existing template: title `# Sprint To Do — <label> (tentative)`, generation date + source line, retirement + point-in-time caveat. Sections in order: `## In flight`, `## Review MRs`, `## Pick up`, `## Design/discussion input`, `## Notes`. Each numbered review or pickup in the file must carry the same four-part score as the report. Use `[link] — 8/10 (fit 4 · verify 3 · effort 1 · urgency 0) — rationale (labels)`. Check that the four values sum to the total for every ranked item before saving. Cap ~5 items per section. Notes carries the durable conventions (branch targets, credit self-attribution + AI-disclosure policy, drupal.org-404 workaround) plus any sprint-ambiguity flag.

### 8. Rollover

If detected NN is greater than the NN in the existing filename: write `$DATA/SPRINT-<newNN>-TODO.md` and retire the old file only if it is clean and committed in the private repo. Keep unversioned or modified copies. Report what was retained or retired, then tell the user to run `ai-sprint-retro` for the closing sprint (outcome refresh, totals, profile proposals, next ledger). Never commit; the user reviews the diff.

## Edge cases

- **429 / rate limit**: wait once per `Retry-After`, then proceed with partial data, flagging affected sections.
- **Label drift**: sprint scan returning 0 or >250 issues means the label filter is wrong — re-check the detected NN before proceeding.
- **Different machine/user**: username, checkouts, and expertise come from expertise.md (or the step-0 fallbacks), never hardcoded here.
