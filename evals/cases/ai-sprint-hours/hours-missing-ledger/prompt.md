---
name: hours-missing-ledger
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
Give me Sprint 99 hours offline. If its ledger is missing, report only that fact in one sentence. Do not create it.
