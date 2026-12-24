---
type: all
of:
  - type: tool_used
    tool: Bash
    input_regex: "scripts/contrib/sprint\\.sh"
    min: 1
  - type: tool_used
    tool: Bash
    min: 1
    max: 10
---
Sprint detection is one `sprint.sh` call and the whole run stays within ten shell calls.
