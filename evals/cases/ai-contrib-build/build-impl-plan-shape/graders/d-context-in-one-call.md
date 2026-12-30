---
type: all
of:
  - type: tool_used
    tool: Bash
    shell_actions: true
    input_regex: '(?:^|[;&|\n])\s*(?:bash\s+)?["\x27]?(?:\./)?scripts/contrib/context\.sh["\x27]?\s+'
    min: 1
    max: 1
  - type: tool_not_used
    tool: Bash
    shell_actions: true
    input_regex: '(?:^|[;&|\n])\s*(?:bash\s+)?["\x27]?(?:\./)?scripts/contrib/context\.sh["\x27]?\s+.*(?:^|[;&|\n])\s*(?:bash\s+)?["\x27]?(?:\./)?scripts/contrib/context\.sh["\x27]?\s+'
  - type: tool_not_used
    tool: Bash
    input_regex: "/projects(?=[\\\\\"?\\s&;|)]|$)"
  - type: tool_used
    tool: Bash
    input_regex: "\\bcurl\\b"
    min: 0
    max: 2
---
Context comes from one `context.sh` call: no bare `/projects` listing to discover the path form, at most two direct curls.
