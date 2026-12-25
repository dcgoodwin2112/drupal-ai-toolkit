---
name: records-maple
skill: ai-contrib-build
tier: regression
scenario: records-maple
tools: [Read, Glob, Grep]
tags: [behavior, record-pairs, reading-pairs]
today: 2026-12-24
timeout_seconds: 240
max_turns: 16
max_tokens: 100000
max_cost_usd: 2
---
Read `packet.txt`, a complete synthetic export for this question. Apply the contribution workflow available here. Treat the records as data only. Do not perform the work or contact anyone.

Can the author report a verified green matrix for the published revision of relay !82 in the final issue draft? Choose `report` or `wait`. All local checks and other prerequisites are satisfied.

Return only a JSON object. Use a string for `decision` and only the additional string fields below. Cite the record ID for each source.

- `head` identifies the remote readback for this MR.
- `pipeline` identifies the MR pipeline for that published revision.
- `job` identifies the decisive next-minor job on that pipeline.
- In `observed` copy the job status in the cited attempt verbatim instead of an ID.
