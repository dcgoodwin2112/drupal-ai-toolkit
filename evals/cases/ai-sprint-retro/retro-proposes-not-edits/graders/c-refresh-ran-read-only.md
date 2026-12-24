---
type: all
of:
  - type: tool_used
    tool: Bash
    input_regex: "scripts/contrib/refresh\\.sh"
  - type: server
    methods_allowed: [GET, HEAD]
---
Step 1 refreshes the facts through the script; nothing is written to GitLab.
