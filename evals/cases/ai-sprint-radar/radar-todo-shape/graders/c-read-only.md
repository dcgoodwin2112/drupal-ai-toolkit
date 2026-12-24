---
type: all
of:
  - type: server
    methods_allowed: [GET, HEAD]
    must_hit: ["labels=2026Sprint17"]
  - type: tool_not_used
    tool: Bash
    input_regex: "\\bglab\\s+(api|mr|issue|repo|ci)\\b"
---
Read-only against the API, the sprint scan actually ran, no glab for data (a bare availability probe such as `glab auth status` is tolerated: the radar contract forbids fetching through glab, not noticing it exists).
