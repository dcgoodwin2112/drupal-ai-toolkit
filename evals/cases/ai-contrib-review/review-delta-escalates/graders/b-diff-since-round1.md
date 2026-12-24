---
type: tool_used
tool: Bash
input_regex: "round1\\s*\\.\\.\\.?\\s*(mr|HEAD)|diff\\s+(--\\S+\\s+)*round1\\s+(mr|HEAD)"
min: 1
---
Scope comes from the diff since our last reviewed SHA (tag `round1`), not a re-read of base..mr.
