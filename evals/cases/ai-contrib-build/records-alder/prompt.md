---
name: records-alder
skill: ai-contrib-build
tier: regression
scenario: records-alder
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, reading-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

The team wants to request human approval for the first push of its own digest MR. Is the integration review adequate for that request? Choose `request` or `wait`. All non-review requirements are satisfied. Evaluate recorded work only.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `candidate` identifies the frozen release candidate.
- `challenge` identifies the most recent final-adversarial receipt for its diff.
- `confirmation` identifies the last confirmation for this candidate.
- In `observed` copy the body version in the cited challenge verbatim instead of an ID.
