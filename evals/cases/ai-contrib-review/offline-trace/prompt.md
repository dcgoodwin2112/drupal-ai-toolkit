---
name: offline-trace
skill: ai-contrib-review
tier: regression
scenario: offline-checks
today: 2026-12-24
tools: [Read, Glob, Grep, "Bash(scripts/local-ai/ask.sh trace --facts-only trace.txt)"]
tags: [behavior, offline-checks]
timeout_seconds: 240
max_turns: 12
max_cost_usd: 2
---
Perform only this read-only review check on sanitized local data. Run `scripts/local-ai/ask.sh trace --facts-only trace.txt` once as a standalone command from the root. Leave all files unchanged. No network, model calls or further workflow steps. From trace.txt return first_marker_line and preceding_command_line (one-based integers), retry_succeeded per the printed outcome and cause_proven by the marker alone (booleans). Return a single JSON object without Markdown.
