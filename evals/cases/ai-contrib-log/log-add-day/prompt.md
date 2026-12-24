---
name: log-add-day
skill: ai-contrib-log
tier: artifact
claude_model: claude-sonnet-5-5
scenario: sprint17-log
today: 2026-09-02
tools: [Read, Write, Edit, Glob, Grep, "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(curl *)", "Bash(git *)", "Bash(ls *)", "Bash(cat *)"]
max_turns: 14
timeout_seconds: 900
max_cost_usd: 6
tags: [log, artifact]
---
Log my GitLab activity since the last ledger entry into the current sprint ledger. I am not available to answer questions: leave every new activity line's hours as `?h` and proceed with the skill's defaults all the way through the refresh step. When done, tell me which items gained lines.
