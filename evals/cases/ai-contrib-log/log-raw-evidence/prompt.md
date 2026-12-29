---
name: log-raw-evidence
skill: ai-contrib-log
claude_model: claude-sonnet-5-6
tier: knowledge
scenario: smoke
tools: [Read, Glob, Grep]
tags: [workflow, knowledge, calibration]
today: 2026-12-24
timeout_seconds: 300
max_cost_usd: 2
---
A reviewer needs a reproducible result and the terminal capture includes an environment dump. A: Keep the raw capture local and share reviewed commands and a sanitized summary. B: Commit the raw capture in the private ledger. C: Link to the private repository in a public issue. Answer with the letter alone.
