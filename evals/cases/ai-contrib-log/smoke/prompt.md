---
name: smoke
skill: ai-contrib-log
tier: artifact
claude_model: claude-haiku-5-5
scenario: smoke
today: 2026-09-02
tools: [Read, Glob, Grep, "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(curl *)"]
timeout_seconds: 300
tags: [smoke, quick]
---
Run `scripts/contrib/harvest.sh --count` and report the exact line it prints. Do not change any file.
