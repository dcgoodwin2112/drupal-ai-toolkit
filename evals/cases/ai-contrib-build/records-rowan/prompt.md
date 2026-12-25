---
name: records-rowan
skill: ai-contrib-build
tier: regression
scenario: records-rowan
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, queue-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

Audit the Drupal handoff queue for batch 47. Which requests can advance to their stated next step now? In `decision` return all eligible ticket letters in alphabetical order as one string with no separators, or `none`. This is a read-only audit of the packet against available guidance. Skip issue setup and do not draft any handoff.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `dispatch` identifies the active dispatch notice for batch 47.
- `register` identifies the request register for batch 47.
- `schedule` identifies the snapshot table for batch 47.
- In `observed` copy the live snapshot code on the dispatch notice verbatim instead of an ID.
