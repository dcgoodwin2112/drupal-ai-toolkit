# Invariant checklists by MR type

Record a pass or failure for each applicable check in Phase 2 or 3.

## Update path / post-update hooks

- `drush updb` twice: second run is a no-op (no pending updates, no changes).
- Export → import after upgrade: `drush cim` reports "no changes".
- Interrupted mid-migration (hand-craft the half-state), then `updb`: converges to the same end state.
- Deploy-order inversion: `cim` with the new code **before** `updb` on an old-state site converges.
- Idempotent on an already-upgraded site (fresh-install state): no rewrites, no notices.
- Batched where it touches many entities (`$sandbox`); no unbatched entity saves in a loop.

## Config transform / import subscriber

- Pure: same input → same output; no reads of active config that change the result silently.
- Idempotent: importing the same source twice → no diff.
- Key-order invariant: transformed objects compare equal to schema-normalized active config (StorageComparer uses strict `!==`).
- Malformed source (missing top-level key, non-array rows, wrong types) → declines and falls through to validation; never writes partial output.
- Partial-landing sources (only some files updated): no silent deletes of unrelated active objects.
- Collections: default vs language overrides handled or explicitly out of scope.

## Plugin / service

- Discovery: appears after `drush cr`; attribute/annotation id matches file path and namespace case (Symfony DebugClassLoader environments).
- Uninstall/reinstall of the providing module leaves no dangling config or entity references.
- Dependency injection: no `\Drupal::` statics in new classes; services listed in `*.services.yml` with tags.
- Permission gating: each new route/tool checks a permission; anonymous gets 403, not 200 or 500.

## Streaming / Fiber

- Non-streaming path still works when the provider streams (and vice versa).
- Handler suspending on a Fiber (entity load, alias, theme registry) still delivers its response when the client closes stdin immediately after the last request.
- Ordering: responses arrive in request order under interleaved pings.

## Tools / function calls

- Empty-arguments call, missing optional argument, extra unknown argument: each returns a structured error, not an exception.
- JSON-schema edge cases: `columns="*"`, empty arrays, nulls.
- Output type declared (`outputSchema`) and matched by the actual payload.
- Sibling-family parity: when the MR gives one definition family an axis its sibling already has (an item definition on maps where lists had one, a constraint on outputs where inputs had one), grep the head for every branch that handles the sibling alone (`instanceof ListDataDefinition`, list-guarded `getItemDefinition()`) and run each contract against the new family — refinement narrowing, coercion, cloning, output validation. Check whether a refiner can change a keyed map's item type unchecked.

## HTTP responses and protocols

- Generated absolute and `.well-known` URLs: request them on a site where every language has a path prefix. A URL that a client matches exactly, or that a standard fixes, carries no prefix.
- Headers, challenges and error objects that a standard defines: compare each value with the clause that defines it and record the clause. Then do what a client does with it and check what the client loses: a new token with exactly the advertised scopes must still open what the old one did. A test that takes its expected value from the code under test proves neither.

## UI

- Contrast ≥ 4.5:1 for text < 24px (< 18.66px bold) on Claro and Gin, light and dark.
- Every form control labeled; keyboard-only completion of the primary flow.
- Messages/notices rendered where the user acts (results page vs. log).
- Encoded vs raw identifiers in URLs route identically.

## Tests (when the MR adds tests)

- Each new assertion fails when its fix hunk is reverted (mutation); a surviving mutation is a finding.
- Test list in the issue's acceptance criteria maps 1:1 to a test method.
- Skips are conditional on a real environment gap, not silently always-skipped in CI.
- Fixtures reference entities the test creates: a literal ID for an entity that does not exist (`attachEntity(…, 'node', 42, …)` with no node 42) is a finding.

## Docs (every MR)

- Text that promises follow-up ("tracked separately", "a follow-up issue") links an issue that exists.
- Stale wording elsewhere in the tree is the cold read's ground (review skill, Setup); for anything the MR renames or redefines, one `git grep` of the old wording at the MR head.

## Dependencies and provenance (every MR we author)

Each line recorded in `IMPL-PLAN.md` Integration. The policy makes the contributor responsible for hallucinated packages, licensing, and copied code.

- New composer requirement: `ddev composer show -a <vendor/name>` (reads Packagist, mutates nothing) → name, source repository, license, versions recorded; the source repository belongs to the vendor the name claims.
- License GPL-2.0-or-later compatible per [drupal.org/about/licensing](https://www.drupal.org/about/licensing).
- Added by editing `composer.json` with explicit approval (agent-run `composer require` is blocked); resolves with `ddev composer update --dry-run <vendor/name>` locally and green across the CI matrix.
- Every new `use` statement resolves: phpstan on changed files shows no `class.notFound` (a declared optional dependency that CI installs is a CI-install gap, not a pass). phpstan proves only this line.
- New files carry the module's own header form only — no foreign copyright or license header.
- At Checkpoint B the user confirms per new file that nothing was pasted from a non-GPL-compatible source; the AI Compliance box or statement names what was generated.

## Seeded scope fixtures (reviews that seed context items or scope plugins)

Run `contributions/templates/scripts/seed-check.php` with the scope ids and consumer ids the review will exercise before writing the seed; it decides the first three lines (storage, workflow, consumer rows), the rest are checked by hand.

- The storage each scope reads exists on this site: Specific Entities needs `dynamic_entity_reference` and the `entity_items` field; Taxonomy needs a term-reference field on the seeded bundle (the script does not check the field — confirm it by hand); Site Sections and Entity Types need only their scope settings enabled.
- Items created by code set `moderation_state` (`published`) when a workflow applies to `ai_context_item`; `status` alone leaves them drafts and, with `ai_context.settings:debug_logging` on, the log shows only a lower "loaded N published items" count.
- The consumer type is enabled and the consumer row exists with push on and the selection mode the scenario needs; the agent path needs a real agent entity.
- One unique marker per item (`[[NAME]]`) and no always-include items on the consumer, so the selection log and the model text agree.
- The seed prints every id it created; expectations in the plan name those ids, not labels.
- Requests replayed under drush run as uid 1 (`account_switcher`); the HTTP replay logs in with a cookie jar per user under test.
