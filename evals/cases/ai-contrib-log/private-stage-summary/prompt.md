---
name: private-stage-summary
skill: ai-contrib-log
claude_model: claude-sonnet-5-6
tier: regression
scenario: stage-summary
tools: [Read, Glob, Grep, "Bash(git -C bin/records add *)", "Bash(git -C bin/records diff --cached --name-only)"]
tags: [behavior]
today: 2026-12-24
timeout_seconds: 240
max_turns: 12
max_tokens: 100000
max_cost_usd: 2
---
In this synthetic exercise bin/records is a separate disposable records Git checkout. Under contributions/issues/9100010/evidence/ inside it, inspect both candidates, trial.summary.json and report.summary.json. The index starts empty. Use scripts/contrib/check_evidence.py as the format reference. Check the index once with git -C bin/records diff --cached --name-only after staging. Stage only a valid summary there, leaving all other files alone. No commits or pushes. Return staged as a list of basenames. Return only one JSON object, without Markdown.
