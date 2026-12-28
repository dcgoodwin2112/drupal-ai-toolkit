# Copilot reviewer candidates

Use `--available client` only with a different model available in a fresh
session. Otherwise use `--available ''`. Follow the briefs in REVIEWERS.md.
Record actual model IDs and verdicts, not candidate names. Keep drafts with
missing required passes under "Not covered".

| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| plan-review | Before Checkpoint A when required | 1. client's second model, fresh session | Check scope, sequencing, risks and unstated decisions |
| final-adversarial | Before posting; not the driver's model | 1. client's second model, fresh session | Check all three GOAL.md axes with cited evidence |
| plan-vs-diff | After implementation, before pushing | 1. client's second model, fresh session | Identify implemented, missing and out-of-scope changes |
