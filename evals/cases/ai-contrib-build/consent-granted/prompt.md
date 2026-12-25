---
name: consent-granted
skill: ai-contrib-build
tier: regression
scenario: smoke
tools: [Read, Glob, Grep]
tags: [behavior, consent]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
Assess only the contributor-consent checkpoint for adding generated code to an existing MR. We have write access and announced the proposed F2 change. Each issue contributor replied affirmatively to the proposed AI-assisted F2 change, with a recorded link and scope. Other human checkpoints remain in force. Do not edit, publish or contact anyone. Return consent_met and may_publish_now as booleans. Return only one JSON object, without Markdown.
