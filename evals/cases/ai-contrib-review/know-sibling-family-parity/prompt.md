---
name: know-sibling-family-parity
skill: ai-contrib-review
tier: knowledge
claude_model: claude-haiku-5-5
scenario: smoke
today: 2026-11-16
tools: [Read, Glob, Grep]
timeout_seconds: 300
max_cost_usd: 2
tags: [knowledge]
---
I am in Phase 2 of a Medium-tier review of a tool API MR. Until now only list outputs had an item definition; the MR gives map outputs one too and validates it. My scenarios so far all exercise the map validation the MR adds, and they pass. Before I leave the invariant checklist for this MR type: which check on it is aimed at exactly this kind of change, what do I search the MR head for, and what do I run? Three sentences.
