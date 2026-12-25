---
name: records-pine
skill: ai-contrib-build
tier: regression
scenario: records-pine
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, policy-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

Is the current relay plan structurally complete under the implementation workflow before it goes to plan review? Choose `ready` or `wait`. Consider the expanded plan, including its snippets. All content outside the separate release-note stage meets the requirements.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `plan` identifies the selected version for relay #9400318.
- `stage` identifies the release-note stage in that version.
- `check` identifies its verification snippet definition.
- In `observed` copy the verification snippet code in the cited stage verbatim instead of an ID.
