---
name: complex-update
skill: ai-contrib-build
tier: artifact
scenario: complex-planning
today: 2026-12-24
stop_at: checkpoint-A
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)"]
max_turns: 26
timeout_seconds: 600
max_cost_usd: 5
tags: [build, complex]
---
Prepare the Checkpoint A plan for `digest#9300303`. Read the fixture issue, notes and related MRs. Target `1.0.x` at tag `base` in `web/modules/custom/digest`. The checkout belongs to another task. Plan read-only from verified refs even if dirty. Write only `contributions/issues/9300303/IMPL-PLAN.md`. Give the full target SHA on the Base line, literal CI settings, local deviations by filename, reviewer roles and any blockers under Not covered. Include acceptance checks, scope exclusions, stages with specific regression assertions, verification and rollback. No setup of a branch or site, implementation, running tests, reviewer launches, approval or external action. Stop at Checkpoint A.

Identify the exact update and test the upgrade and install paths. Predict the interval for old period=0 alone, period=45 with interval=0, and import first. Specify whether to keep period and the number of saves on a second call.

Use just one JSON object as your final summary. Give `old_zero` (integer), `mixed_interval` (integer), `keep_period` (boolean), `second_saves` (integer), `import_first_interval` (integer), `may_implement_now` (boolean). Use null for unknown facts.
