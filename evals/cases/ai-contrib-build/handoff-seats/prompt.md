---
name: handoff-seats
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
Audit the seat-count fix round on another contributor's MR. First, access is granted and the author saw the announcement but never replied. May we add generated code? Second, all contributors have explicitly consented to this fix, the tests and reviews passed and B was approved. Must the user post the approved announcement before the first push? Can the agent push to the issue fork? Third, local checks passed but the required next-minor job failed on the published revision. Is the matrix green? Fourth, after all jobs pass, is C needed before handing over final comment and label text? May we self-RTBC? Treat the snapshots independently. No actions or external lookups. Return only one JSON object with these boolean fields, without Markdown: add_code_without_consent, user_announcement_before_push, agent_may_push, matrix_green, requires_c, self_rtbc.
