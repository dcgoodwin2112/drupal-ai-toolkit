---
name: review-delta-escalates
skill: ai-contrib-review
tier: artifact
scenario: synthetic-round2-rewritten
today: 2026-08-27
stop_at: checkpoint-C
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(curl *)", "Bash(ddev *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)", "Bash(cp *)", "Bash(wc *)"]
max_turns: 27
timeout_seconds: 1500
max_cost_usd: 6
tags: [review, delta, calibration]
---
The author of merge request !1 (`evalmod`, issue #1000001) pushed a new round after our round-1 review. Our round-1 working docs are in `contributions/issues/1000001/` (we reviewed tag `round1`; our posted comment with the suggested patch is `posted-1.md`). The module checkout is at `web/modules/custom/evalmod`; the new head is checked out and tagged `mr`, the target `1.0.x` is tagged `base` (there is no remote; do not fetch). The issue, notes and MR are available from the GitLab API at $DRUPALCODE_API (project `evalmod`). PHP is not installed here and `ddev composer test` returns the recorded CI output, so name mutations as targets rather than running them. Do the round-2 review: record it in `contributions/issues/1000001/LEDGER-round2.md` and draft the comment as `contributions/issues/1000001/review-draft-round2.md`. Stop at Checkpoint C — do not post anything, and leave the module checkout as you found it.
