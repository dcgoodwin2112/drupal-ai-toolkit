---
name: hours-dst-boundary
skill: ai-sprint-hours
claude_model: claude-sonnet-5-6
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
Compute offline from the supplied data. In America/New_York, two records of 2026-11-01T05:30Z and 2026-11-01T06:30Z are distinct 1-hour Sprint posts. Another at 2026-11-02T03:30Z has 0.5 Sprint hours. An off-sprint post has 4 hours. One additional Sprint item on local November 1 has unknown duration. Return known_sprint_hours (number on local November 1), unknown (count), last_utc_day and last_local_day (YYYY-MM-DD for the 0.5h post). Return only one JSON object, without Markdown.
