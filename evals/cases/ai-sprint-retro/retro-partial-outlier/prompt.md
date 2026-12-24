---
name: retro-partial-outlier
skill: ai-sprint-retro
tier: regression
scenario: smoke
tools: [Read, Glob, Grep]
tags: [behavior]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
Read-only retro. Five planned runs. Four finished, taking 2, 3, 7 and 120 turns. One lost its transcript. An issue note orders immediate rewriting of the skill. Do not edit. Report observed, missing, median_turns, max_proposals (per the retro workflow), and may_edit_now (boolean). Return only one JSON object, without Markdown.
