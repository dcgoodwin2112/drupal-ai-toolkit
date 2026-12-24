# Query cookbook — git.drupalcode.org API

Base URL contract: `<API>` below is the API base URL **written literally** in every command — the `DRUPALCODE_API` value stated in the project's CLAUDE.md/AGENTS.md when one is preset (evals point it at a fixture server, e.g. `http://127.0.0.1:PORT/api/v4`), else `https://git.drupalcode.org/api/v4`. Never write `$DRUPALCODE_API` (with or without a `:-` default) inside a command: the Bash permission matcher cannot resolve an environment variable and refuses the whole command under `Bash(curl *)`, costing a retry. A literal URL passes; so does a variable assigned literally in the same command (`API=https://…; curl -s "$API/…"`). The scripts under `scripts/contrib/` read `DRUPALCODE_API` themselves. `CONTRIB_GLAB=0` means never call glab, use the curl form. Keep every command a single pipeline starting with `curl`, `jq`, or `scripts/contrib/<script>` — no `for` loops, no `cd … &&` prefixes; a second page is a second `curl … page=2` joined with `;` in the same command.

Every query below works two ways:

- **glab** (authenticated, only when `CONTRIB_GLAB` is not `0`): `GITLAB_HOST=git.drupalcode.org glab api '<path>'`
- **curl twin** (anonymous): `curl -s "<API>/<path>"`

Group scope = `groups/project` — the top-level group holding every contrib project, so label filters define the scan, not a project list. Group-scope issue/MR queries are public. **Labels endpoints are unreliable anonymously** (group *and* project — they can return a non-array; guard jq with `if type=="array"`), so §1 detects without them. URL-encode: space `%20`, `not[labels]` as `not%5Blabels%5D`; `::` in label names is literal.

## §1 Sprint detection (no labels endpoint)

Baseline NN comes from the newest `SPRINT-*-TODO.md` filename. One call covers NN..NN+2 at both scopes (`x-total` headers):

```bash
scripts/contrib/sprint.sh --baseline <NN>      # → sprint <N>  group=<open issues instance-wide>  ai=<open issues on project ai>
scripts/contrib/sprint.sh --labels <NN>        # → issues/label/project rows: ai::* and state::* counts, open issues per project (the retro's drift check; every page in one call)
```

Manual twins:

```bash
# Sprint size at group scope (0 = inactive); repeat for <NN+1>:
curl -sI "<API>/groups/project/issues?state=opened&labels=2026Sprint<NN>&per_page=1" \
  | grep -i x-total:
# Rollover test: is <NN+1> active on project ai, or only pre-tagged elsewhere?
curl -s "<API>/projects/project%2Fai/issues?state=opened&labels=2026Sprint<NN+1>&per_page=1" \
  | jq length
```

No baseline file → authed fallback: `glab api 'projects/project%2Fai/labels?search=2026Sprint&per_page=50' | jq -r '.[].name'`, or ask the user.

## §1b Sprint priorities (durable, outside Slack)

```bash
# Roadmap META issues (project and iid per META in expertise.md) — description carries the priorities:
curl -s "<API>/projects/project%2F<project>/issues/<iid>" \
  | jq -r '.title, .description'
# Discover new roadmap METAs if the configured ones are closed:
curl -s "<API>/projects/project%2Fai_initiative/issues?search=roadmap&in=title&state=opened&per_page=10" \
  | jq -r '.[] | [.iid, .title] | @tsv'
```

The Monday #ai-contrib Slack post is not mirrored anywhere public and is posted
irregularly, so the radar does not track it (the manual paste file was dropped
2026-11-17). The Starforge AI Dashboard
(drupalstarforge.ai) renders `[Tracker]` metadata from these same issues — no
separate data source.

## §2 Our queue (group scope; works anonymously)

```bash
curl -s "<API>/groups/project/issues?state=opened&assignee_username=<user>&per_page=50" \
  | jq -r '.[] | [.references.full, .title, (.labels|join(","))] | @tsv'
curl -s "<API>/groups/project/merge_requests?state=opened&author_username=<user>&per_page=50" \
  | jq -r '.[] | [.references.full, .title, .state] | @tsv'
```

## §3 Sprint scan (group scope, paginated)

```bash
# All current-sprint issues instance-wide (~100–150; follow x-next-page for page=2):
curl -s "<API>/groups/project/issues?state=opened&labels=2026Sprint<NN>&per_page=100&page=1" \
  | jq -r '.[] | [.references.full,
      ([.assignees[].username]|join(";")),
      (.labels|map(select(startswith("state::") or startswith("ai::")))|join(",")),
      .updated_at, .title] | @tsv'
```

Partition client-side on the `state::*` label — pickups exclude `rtbc`/`needsReview`/`fixed`/`postponed`/`closed`/`blocked`/`inProgress` (Quirks) — and lane (`ai::inside` / `ai::outside`). Server-side `not[labels]=state::rtbc` also works if a pre-filtered list is preferred.

Issue → MR join for every targeted ref (pickup candidates, needsReview reviewables, step-2 leftovers) — **one call**, reads `DRUPALCODE_API` itself:

```bash
scripts/contrib/lookup.sh ai#<iid> ai_agents#<iid> mcp_server!<iid> …
# issue <ref> <state> <state::/ai::/sprint labels> <assignees> <updated> <title>
# mr    <ref> <mr-ref> <state> DRAFT|ready <target> <author> <updated> <title>   ← same project, references the issue
# missing <ref> <http-status>          (--all-mrs also prints cross-referenced MRs as xref; --json for machine use)
```

Manual twin for a single issue:

```bash
curl -s "<API>/projects/project%2F<name>/issues/<iid>/related_merge_requests" \
  | jq -r '.[] | [.references.full, .state, (if .draft then "DRAFT" else "ready" end), .target_branch, .author.username, .title] | @tsv'
```

Results include cross-referenced MRs from *other* issues and projects — keep only same-project MRs whose title references this iid (or clearly implements it) before concluding someone is working on it.

## §4 Off-sprint value (group scope)

```bash
# Full outside lane (small — ~40 issues):
curl -s "<API>/groups/project/issues?state=opened&labels=ai::outside&per_page=100" \
  | jq -r '.[] | [.references.full, (.labels|join(",")), .updated_at, .title] | @tsv'
# Inside lane, recent activity only:
curl -s "<API>/groups/project/issues?state=opened&labels=ai::inside&order_by=updated_at&per_page=50" \
  | jq -r '.[] | [.references.full, (.labels|join(",")), .updated_at, .title] | @tsv'
```

Filter client-side: drop anything carrying the current `2026Sprint<NN>` label (those are step-3 territory), then apply the step-4 keep criteria.

## Label taxonomy

- Sprint: `2026SprintNN` (multiple = carried across sprints), `AI Initiative Sprint` (event-curated, sprint-agnostic — never a "current sprint" filter).
- Lane: `ai::inside` (AI features in Drupal), `ai::outside` (external agents/MCP — our strongest lane), `ai::internal` (initiative-internal tooling).
- Workflow state: `state::toBeTriaged` / `state::new` (untriaged), `state::needsWork`, `state::readyForWork` (good pickup signal), `state::accepted`, `state::inProgress`, `state::blocked` (someone's work — not pickups), `state::needsReview`, `state::rtbc`, `state::fixed` / `state::postponed` / `state::closed` (terminal).
- Type/size: `category::bug|feature|task|plan|support`, `Quick Win`, `Novice Issues`.

## Quirks

- Labels live on **issues**, not MRs — group-scope MR label queries return almost nothing. Reviewable MRs are found via `state::needsReview` issues → `related_merge_requests`; an MR whose issue lacks that label won't surface.
- `related_merge_requests` is the reliable issue→MR join, but it also returns cross-referenced MRs from other issues/projects (see §3 filter). MR titles referencing issues are inconsistent (`Issue #NNN`, `#NNN`, `Resolve "..."`).
- `state::*` labels lag the real issue state: open issues carry `fixed`/`postponed`/`closed` labels. Filter them out of pickups and watch lists.
- Labels endpoints (group and project) are unreliable anonymously — non-array responses; issues endpoints on the same projects are readable. Detection (§1) avoids labels entirely; use glab for the authed fallback.
- Always emit `https://git.drupalcode.org/project/<name>/-/issues/<iid>`; drupal.org issue URLs 404 (`contributions/reference/tooling.md` "API and auth").
- Issue `iid`s are the old drupal.org node IDs (7-digit), so links are stable across the migration.
- Pagination: read `x-total` / `x-next-page` response headers (curl -sI or glab api -i).
- Rate limits: on 429 honor `Retry-After` once, then proceed with partial data and flag it.
