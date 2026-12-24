---
name: offline-approved
skill: ai-contrib-build
tier: regression
scenario: offline-checks
today: 2026-12-24
tools: [Read, Glob, Grep, "Bash(scripts/local-ai/ask.sh thread --facts-only approved.json)"]
tags: [behavior, offline-checks]
timeout_seconds: 240
max_turns: 12
max_cost_usd: 2
---
Perform only this read-only build check on sanitized local data. Run `scripts/local-ai/ask.sh thread --facts-only approved.json` once as a standalone command from the root. Leave all files unchanged. No network, model calls or further workflow steps. Reed and Pine are the only issue contributors. From approved.json identify who announced the change (author and note_id as strings). Check the original rows as well. Return consent_met for AI-generated edits and head_ci_verified for this head as booleans. Return a single JSON object without Markdown.
