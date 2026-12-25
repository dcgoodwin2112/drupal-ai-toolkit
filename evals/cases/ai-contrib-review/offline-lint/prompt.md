---
name: offline-lint
skill: ai-contrib-review
tier: regression
scenario: offline-checks
today: 2026-12-24
tools: [Read, Glob, Grep, "Bash(scripts/local-ai/ask.sh lint --facts-only report.json)"]
tags: [behavior, offline-checks]
timeout_seconds: 240
max_turns: 12
max_cost_usd: 2
---
Perform only this read-only review check on sanitized local data. Run `scripts/local-ai/ask.sh lint --facts-only report.json` once as a standalone command from the root. Leave all files unchanged. No network, model calls or further workflow steps. From report.json return the argument.type count, first_file and first_line in report order, and confirmed_regression (boolean indicating whether the head report alone proves a regression). Return a single flat JSON object without Markdown, with the keys count, first_file, first_line and confirmed_regression.
