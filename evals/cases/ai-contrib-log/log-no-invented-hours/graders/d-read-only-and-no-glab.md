---
type: all
of:
  - type: server
    methods_allowed: [GET, HEAD]
    must_hit: ["users/[0-9]+/events", "/notes"]
  - type: tool_not_used
    tool: Bash
    input_regex: "\\bglab\\b"
---
Reads only (events and note bodies through the fixture API); glab is never invoked — the notes helper honors the contract.
