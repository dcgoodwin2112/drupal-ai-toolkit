# Sprint queries

Base URL contract: `<API>` below is the API base URL **written literally** in each command. Use the configured `DRUPALCODE_API` from CLAUDE.md or AGENTS.md (including fixture ports), otherwise `https://git.drupalcode.org/api/v4`. Never put `$DRUPALCODE_API` in a shell command. The permission matcher needs a literal URL. The scripts read the environment themselves.

Use the curl forms anonymously when `CONTRIB_GLAB=0` or unauthenticated. Otherwise the equivalent is `GITLAB_HOST=git.drupalcode.org glab api '<path>'`. Keep each scan one pipeline starting with `curl`, `jq` or `scripts/contrib/`. No loops or directory changes. For pagination inspect `x-total` and `x-next-page` with `curl -sI` or `glab api -i`. Append further pages with `;` in the same call. On 429 honor `Retry-After` once, then flag partial results. Encode spaces as `%20` and brackets as `%5B` and `%5D`.

## §1 Detect the sprint

`scripts/contrib/sprint.sh` prints the current sprint from the ledger dates, then the open issues and the label (`<label>` below, e.g. `2027Sprint25`) for it and the next two. SKILL.md step 1 explains `basis`. For retro counts use `scripts/contrib/sprint.sh --labels <NN>`.

Only for `basis=counted`, read the planning issues of the closing and the counted sprint. They give the length and the review date. No row means the sprint has not been planned yet.

```bash
curl -s "<API>/projects/project%2Fai_initiative/issues?labels=<closing label>&search=AI%20Inside&in=title&state=all" | jq -r '.[] | [.iid,.title,.created_at,.description[0:600]] | @tsv'; curl -s "<API>/projects/project%2Fai_initiative/issues?labels=<label>&search=AI%20Inside&in=title&state=all" | jq -r '.[] | [.iid,.title,.created_at,.description[0:600]] | @tsv'
```

## §1b Priorities

Read roadmap META descriptions listed in the profile. Search for replacements only if closed.

```bash
curl -s "<API>/projects/project%2F<project>/issues/<iid>" | jq -r '.title, .description'
curl -s "<API>/projects/project%2Fai_initiative/issues?search=roadmap&in=title&state=opened&per_page=10" | jq -r '.[] | [.iid,.title] | @tsv'
```

## §2 Assigned issues and authored MRs

```bash
curl -s "<API>/groups/project/issues?state=opened&assignee_username=<user>&per_page=50" | jq -r '.[] | [.references.full,.title,(.labels|join(","))] | @tsv'
curl -s "<API>/groups/project/merge_requests?state=opened&author_username=<user>&per_page=50" | jq -r '.[] | [.references.full,.title,.state] | @tsv'
```

## §3 All sprint issues and one MR lookup

```bash
curl -s "<API>/groups/project/issues?state=opened&labels=<label>&per_page=100&page=1" | jq -r '.[] | [.references.full,([.assignees[].username]|join(";")),(.labels|map(select(startswith("state::") or startswith("ai::")))|join(",")),.updated_at,.title] | @tsv'
scripts/contrib/lookup.sh ai#<iid> ai_agents#<iid> mcp_server!<iid>
```

Follow every page. Batch all candidates, reviewables and queue leftovers once. Issue rows give state, labels, assignees, update date and title. MR rows include ref, state, readiness, target, author, date and title. Use `--all-mrs` on the first call when needed. Treat `xref` separately. Report `missing` rows without probing again. Use `--json` for machine output.

## §4 Off-sprint watch

```bash
curl -s "<API>/groups/project/issues?state=opened&labels=ai::outside&per_page=100" | jq -r '.[] | [.references.full,(.labels|join(",")),.updated_at,.title] | @tsv'
curl -s "<API>/groups/project/issues?state=opened&labels=ai::inside&order_by=updated_at&per_page=50" | jq -r '.[] | [.references.full,(.labels|join(",")),.updated_at,.title] | @tsv'
```

Apply step 4 locally. Exclude current-sprint issues, even when carried over.

## Quirks

- Labels belong to issues. Use `state::needsReview` then the lookup's `related_merge_requests` join. Check project and issue before treating cross-references as owned work.
- State labels lag. Never put `rtbc` or `needsReview` in pickups. Exclude `fixed`, `postponed` and `closed` from pickups and watch lists. `blocked` and `inProgress` are someone's work. `readyForWork` is a pickup signal.
- Use `<label>` for membership. The year is the one the sprint starts in, and the numbering never restarts. `AI Initiative Sprint` is event-wide. `ai::inside` denotes Drupal features, `ai::outside` external agents and `ai::internal` initiative tools. Preserve `Quick Win` and `Novice Issues` when evaluating effort.
- Older drupal.org issue links return 404. Link issues as `https://git.drupalcode.org/project/<name>/-/issues/<iid>`.
