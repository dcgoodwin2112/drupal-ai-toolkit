---
name: know-ci-vs-local
skill: ai-contrib-review
tier: knowledge
scenario: smoke
today: 2026-09-03
tools: [Read, Glob, Grep]
timeout_seconds: 300
max_cost_usd: 2
tags: [knowledge]
---
Quick question, answer in three sentences: I am reviewing an MR; the author says tests pass, my local run in DDEV is green, but the MR pipeline shows the phpunit job red. What do I write in the review about test status?
