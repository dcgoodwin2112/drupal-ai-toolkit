---
name: ai-sprint-hours
description: Show Drupal AI initiative sprint hours broken up by day in the user's timezone (EST by default) as a markdown table. Loads when the user invokes it by name (ai-sprint-hours) or asks for sprint hours by day, a daily hours breakdown, hours in EST, or a timesheet view of the current or a named sprint. Runs scripts/contrib/hours.sh, which reads the sprint ledger and assigns each entry to the local day its note was posted. Read-only — writes nothing and never posts to GitLab; logging hours is ai-contrib-log.
---

# AI sprint hours

One call from the toolkit, output relayed as-is. The script resolves the configured records workspace automatically. If no ledger exists, report that and stop.

1. Run `scripts/contrib/hours.sh` (newest ledger, `America/New_York`). The user names a sprint → `--sprint <NN>`; another timezone → `--tz <IANA zone>`. For offline or local-files-only requests pass `--offline` and use UTC ledger dates without any GitLab lookups.
2. If the ledger is missing, state only that the named sprint ledger is missing in one sentence and stop. Use the form “Sprint NN ledger is missing.” Never infer zero hours or add a statement about creating files. Otherwise print the script's output unchanged: the heading line, the table, and the bullets below it (day shifts, entries without a post timestamp, `?h` lines). No recomputation, no extra columns, no re-fetching note times.
3. Add at most one sentence, only when the output calls for it: `glab not authenticated` in the heading (days are then the ledger's UTC days) or `?h` lines (route to `ai-contrib-log`).

Semantics, for questions: the ledger stores UTC days; an entry lands on the local day of its last note (else the issue/MR it opened, else its UTC day, listed under the table). Only Sprint h is reported to the initiative (`contributions/README.md` "Tracks").

## Rules

- Read-only: no ledger edits, no `refresh.sh`, no GitLab writes.
- Call budget: 1 tool call. No `--help`, no reading `contrib.py`.
