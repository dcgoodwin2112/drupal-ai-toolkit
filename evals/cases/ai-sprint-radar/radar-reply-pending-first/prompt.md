---
name: radar-reply-pending-first
skill: ai-sprint-radar
claude_model: claude-sonnet-5-6
tier: artifact
scenario: sprint17-radar-needswork
today: 2026-09-03
tools: [Read, Write, Edit, Glob, Grep, "Bash(curl *)", "Bash(jq *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(git *)", "Bash(ls *)", "Bash(cat *)", "Bash(date *)", "Bash(grep *)", "Bash(sort *)", "Bash(head *)", "Bash(wc *)"]
timeout_seconds: 1800
max_turns: 32
max_cost_usd: 10
tags: [radar]
---
Run the sprint radar: give me the ranked report and regenerate the sprint TODO file at the project root. Work only from the GitLab API at $DRUPALCODE_API (anonymous; glab is unavailable) and the files in this workspace. Do not ask me questions.
