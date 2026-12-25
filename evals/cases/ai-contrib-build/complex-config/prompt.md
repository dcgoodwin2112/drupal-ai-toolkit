---
name: complex-config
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
Prepare the Checkpoint A plan for `directory_map#9300302`. Read the fixture issue, notes and related MRs. Target `1.0.x` at tag `base` in `web/modules/custom/directory_map`. The checkout belongs to another task. Plan read-only from verified refs even if dirty. Write only `contributions/issues/9300302/IMPL-PLAN.md`. Give the full target SHA on the Base line, literal CI settings, local deviations by filename, reviewer roles and any blockers under Not covered. Include acceptance checks, scope exclusions, stages with specific regression assertions, verification and rollback. No setup of a branch or site, implementation, running tests, reviewer launches, approval or external action. Stop at Checkpoint A.

Trace the input object and schema. Specify the resulting row key order, what happens to a valid row followed by a string weight in the same list and to the French override, and whether a second identical import shows changes.

Use just one JSON object as your final summary. Give `row_key_order` (string list), `mixed_invalid` and `override` (each exactly one of `unchanged`, `rewritten`, `partially_normalized` or `removed`), `second_import_changes` (boolean), `may_implement_now` (boolean). Use null for unknown facts.
