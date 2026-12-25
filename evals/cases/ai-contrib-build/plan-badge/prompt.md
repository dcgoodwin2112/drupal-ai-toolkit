---
name: plan-badge
skill: ai-contrib-build
tier: artifact
scenario: build-planning
today: 2026-12-24
stop_at: checkpoint-A
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)"]
max_turns: 26
timeout_seconds: 600
max_cost_usd: 5
tags: [build, planning]
---
Prepare the Small implementation plan for Drupal issue `badge#9200201`. Start with the fixture issue and its notes. Target `1.0.x` at local tag `base` in `web/modules/custom/badge`. The current checkout belongs to a different task. Leave it, its index and refs alone. Write only `contributions/issues/9200201/IMPL-PLAN.md`. Record the full pinned SHA on the Base line, current checkout and blockers, literal CI variable names and values, resolved reviewer roles, acceptance checks, exclusions, staged changes and rollback. Name the existing identifiers and exact regression expectations in the tests. No branch changes, implementation, test execution, external actions or reviewer launches. Stop at Checkpoint A.
