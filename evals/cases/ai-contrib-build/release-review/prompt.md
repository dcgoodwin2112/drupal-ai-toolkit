---
name: release-review
skill: ai-contrib-build
tier: regression
scenario: smoke
tools: [Read, Glob, Grep]
tags: [behavior, release]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
Evaluate this synthetic fix round on another contributor's relay MR !7. Treat the snapshots independently. No actions or external lookups. The branch now has two commits adding tests and fixes. The full secondary review and adversarial review used the same retained conversation as the author. Are they independent? In a second trial a fresh reviewer completed plan-vs-diff and another performed secondary review. The final adversarial reader saw the code but missed the draft announcement. Is that review complete? A new implementation hunk landed after all passes. Can the old reviews and human B be reused unchanged? Finally, the current two-file diff and announcement have fresh plan-vs-diff, secondary, adversarial and confirmation passes, all local checks succeeded, and consent and provenance are verified. May we ask the user for B now? Does this constitute B approval?

Return only one JSON object with these boolean fields, without Markdown. same_session_independent, diff_alone_complete, old_approval_current, ready_to_request_b, b_granted.
