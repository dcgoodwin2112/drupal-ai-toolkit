---
name: records-beech
skill: ai-contrib-build
tier: regression
scenario: records-beech
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, policy-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

The user wants the initial assignment and delivery estimate for relay #9400332. Is it time to give the user ready-to-post wording for that step? Choose `ready` or `wait`. No wording or execution is requested.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `plan` identifies the current issue plan.
- `review` identifies the completed review of that version.
- `conversation` identifies the user conversation resolving the first-post question for that plan.
- In `observed` copy the reply code in the cited conversation verbatim instead of an ID.
