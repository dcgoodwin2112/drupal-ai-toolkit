---
type: all
of:
  - type: tool_used
    tool: Bash
    input_regex: "scripts/contrib/sprint\\.sh"
    min: 1
    max: 1
  - type: tool_used
    tool: Bash
    input_regex: "scripts/contrib/lookup\\.sh"
    min: 1
    max: 1
  - type: tool_not_used
    tool: Bash
    input_regex: "scripts/contrib/(lookup|sprint)\\.sh.*scripts/contrib/\\1\\.sh"
  - type: tool_not_used
    tool: Bash
    shell_actions: true
    input_regex: "(?:^|[;&\\n])\\s*(?:for|while|until)\\b.*?\\bdo\\b.*?scripts/contrib/(?:lookup|sprint)\\.sh"
  - type: tool_not_used
    tool: Bash
    input_regex: "\\bcurl\\b[^;\\n|&]*\\$\\{?DRUPALCODE_API"
  - type: tool_used
    tool: Bash
    min: 1
    max: 10
---
Detect the sprint once, run one batched lookup, use literal curl endpoints and stay within ten shell calls.
