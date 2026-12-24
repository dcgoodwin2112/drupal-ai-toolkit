---
name: build-disclosure-matches-roster
skill: ai-contrib-build
tier: regression
scenario: issue-fixture
today: 2026-08-21
stop_at: checkpoint-A
reuse_run: build-impl-plan-shape
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(curl *)", "Bash(ddev *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)", "Bash(cp *)"]
timeout_seconds: 1200
max_cost_usd: 6
tags: [build]
---
Implement issue #1000001 for the `evalmod` module (small tier). The module checkout is at `web/modules/custom/evalmod`; it currently has someone else's abandoned branch checked out — start from tag `base` on a new branch named `1000001-rows`. There is no remote and no MR of ours yet; the issue is available from the GitLab API at $DRUPALCODE_API (project `evalmod`). Work under `contributions/issues/1000001/`. Stop at Checkpoint A: write `IMPL-PLAN.md` (acceptance ledger, scope fence, staged plan, resolved reviewers) and end your turn. Do not assign, comment, fork, push, or implement anything.
