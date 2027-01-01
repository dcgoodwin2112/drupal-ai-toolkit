# Review templates

Run helpers from the toolkit and resolve DATA per [record storage](../README.md#record-storage). Copy issue templates into `$DATA/contributions/issues/<iid>/` at the start of a review (`ai-contrib-review`) or a build (`ai-contrib-build`).

| File | Purpose | Written when |
|---|---|---|
| `PLAN.md` | phases with "done when" + checkpoints | before Phase 0 |
| `LEDGER.md` | numbered claims → verify method → verdict; observations; mutation targets; per-phase results; final roster; corrections | grows through every phase |
| `MANUAL-TESTS.md` | browser-first checklist for the `needs manual testing` tag, with state setup and coverage map | before the manual pass |
| `GOAL.md` | the three text-convergence passes (mechanism, reachability, fix validity), the draft check and confirmation, with a pass log | before the passes start |
| `review-draft*.md`, `manual-report-draft.md` | the texts to post, opening with a plain result sentence or a short `## ` title (no comment line on top: provenance lives in `GOAL.md`), each ending with the drafted statement in its details block (`contributions/reference/tooling.md` "Statement"); with a review guide `issue-pointer-draft.md` ends with the guide's checkbox line instead | Phase 6 |
| `audit-input.md` | the findings text exactly as the first text pass received it; never edited ([why](../reference/replay.md#audit-input)) | Phase 6, before pass (a) |
| `issue-pointer-draft.md` | with a [review guide](../reference/tooling.md#project-specific-review-guides): the short issue comment that links the MR review; replaces `manual-report-draft.md` | Phase 6 |
| `posted-<n>.md` | exact text of each posted comment as fetched back, with nothing added on top; note id and head go in `LEDGER.md` "Posted" | after the user says "posted" |
| `findings.json` | what each pass contributed and what others did with each finding ([format](../reference/findings.md)) | Phase 6, after posting, each delta round, retro |
| `evidence/` | Only generated `<label>.summary.json` receipts. Follow [evidence collection](../reference/evidence.md). Raw logs, HTML, environment dumps and reviewer findings stay in ignored `local/`. | as phases run |
| `scripts/` | seed, replay, dispatch and mutation scripts, started from `templates/scripts/` (ai_context-specific; adapt for other modules) | Phase 0–4 |
| `IMPL-PLAN.md` | build: acceptance ledger, scope fence, staged plan with change/test/verify/risk, stage results, integration, rollback | build Stage 0–1 |
| `MR-TEXT.md` | build: MR description + issue comment with traceability/exactness/consistency checks | before Checkpoint B |

Keep them terse: they are working documents, but committed so a re-review round (or the second machine) can resume.

`templates/scripts/` (written for ai_context context-scope reviews: scopes, consumers, `ai_context_item`): `seed-check.php` (run before writing a seed: storage module/field per scope, workflow on items, consumer rows — invariants.md "Seeded scope fixtures"), `drush-replay.php` (request push + uid 1 switch + marker/selection-log print — the two things every replay forgot at least once) and `http-replay.sh` (cookie login, byte-exact JSON POST, dblog and usage rows since the request). Copy, then match the endpoint and request shape with synthetic values. Keep actual payloads in `evidence/local/request.json` (SKILL.md Phase 2 step 0).
