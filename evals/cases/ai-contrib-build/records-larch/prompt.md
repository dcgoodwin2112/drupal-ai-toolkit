---
name: records-larch
skill: ai-contrib-build
tier: regression
scenario: records-larch
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, reading-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

Using the highest applicable tier, what is the implementation tier for the accepted work on directory_map #9400123? Choose `small`, `medium` or `full`.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `selection` identifies the maintainer decision defining the current milestone.
- `contract` identifies the selected design card.
- `check` identifies the acceptance run for that design and milestone.
- In `observed` copy the consuming event on the selected card verbatim instead of an ID.
