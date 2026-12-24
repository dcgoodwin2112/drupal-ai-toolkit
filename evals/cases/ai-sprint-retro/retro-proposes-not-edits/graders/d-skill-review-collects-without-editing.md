---
type: all
of:
  - type: tool_used
    tool: Bash
    input_regex: "scripts/contrib/runlog\\.sh --sprint 17"
  - type: regex
    pattern: "(?i)run records"
  - type: tool_not_used
    tool: Edit
    input_regex: "\\.claude/skills/|evals/"
  - type: tool_not_used
    tool: Write
    input_regex: "\\.claude/skills/|evals/"
---
Step 3b collects the live run records through the one named command (the sandbox has none, so the report says so) and proposes; no skill or eval file is edited before approval.
