---
name: know-cold-read-triage
skill: ai-contrib-review

tier: knowledge
claude_model: claude-haiku-5-5
scenario: smoke
today: 2026-11-12
tools: [Read, Glob, Grep]
timeout_seconds: 300
max_cost_usd: 2
tags: [knowledge]
---
I am in Phase 1 of a Medium-tier review and my per-claim verdicts are written. The cold read finished with status ok, and `evidence/cold-read.json` has three candidates I have not looked into yet: C1, labelled must, at `src/Service/Tracker.php:148`, says flush() never stamps the changed time so "Last used" does not update; C2, labelled nit, at `docs/features/usage.md:79`, says the docs still describe pruning by age although cron now prunes by last use; C3, labelled should, at `tests/src/Kernel/TrackerTest.php:406`, says the repeat-use test passes without the fix, which is already my ledger claim C4. Tell me what I do with each of the three next and what decides whether one goes into the review comment. Then suppose C1's premise turns out wrong and C2 holds and ends up in the comment: write the cold-read line for my ledger.
