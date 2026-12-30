---
name: know-protocol-response
skill: ai-contrib-review
tier: knowledge
claude_model: claude-haiku-5-5
scenario: smoke
today: 2026-12-30
tools: [Read, Glob, Grep]
timeout_seconds: 300
max_cost_usd: 2
tags: [knowledge]
---
I am in Phase 2 of a Medium-tier review. The MR makes an API endpoint answer a denied request with a 403 and a `WWW-Authenticate` header, which carries a `scope` value and the absolute URL of a `.well-known` metadata document. The MR's kernel test compares the header with the output of the service that builds it and passes, and `curl` on my site shows the header. Which checks on the invariant checklist for this MR type are still open, and what exactly do I run or compare for each? Four sentences.
