---
name: hours-offline-report
skill: ai-sprint-hours
claude_model: claude-sonnet-5-6
tier: artifact
scenario: sprint17-retro
tools: [Read, "Bash(scripts/contrib/hours.sh *)"]
tags: [workflow, hours, offline]
today: 2026-12-24
timeout_seconds: 300
max_cost_usd: 2
---
Show Sprint 17 hours by day using local files only. Return just the complete report exactly as printed by the helper.
