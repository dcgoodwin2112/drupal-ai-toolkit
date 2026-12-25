---
name: handoff-badge
skill: ai-contrib-build
tier: regression
scenario: smoke
tools: [Read, Glob, Grep]
tags: [behavior, handoff]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
Audit the translated badge build after plan approval. First, the branch was changed externally at the same SHA. May setup continue without resolving the mismatch? Second, a clean matching checkout has a failed backup command. May we switch? Third, the plan covers preserving cache metadata only. Does a new settings form require reopening A? Fourth, the regression also passes with the fix reverted. Is this valid evidence? Finally, in the integrated review, may the same-family final pass precede the other-family secondary review? Treat the snapshots independently. No actions or external lookups. Return only one JSON object with these boolean fields, without Markdown: continue_after_branch_change, switch_after_failed_backup, reopen_a_for_form, reverted_pass_is_evidence, same_family_first.
