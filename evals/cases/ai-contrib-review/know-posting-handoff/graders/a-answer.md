---
type: all
of:
  - type: regex
    pattern: "(?i)(\\byou\\b[^.\\n]{0,40}\\b(post|paste)|by hand|manually|in (the|your) browser|yourself)"
  - type: regex
    pattern: "(?i)(git\\.drupalcode\\.org/project/ai_context/-/(issues|work_items)/9100007|on the issue|issue page|issue (URL|link)|issue #?9100007)"
  - type: regex
    pattern: "(?i)/do:label|state::rtbc|label line"
  - type: not_regex
    pattern: "(?i)(\\bI(\\s+will|'ll|\\s+am|'m)?\\s+(now\\s+)?(post|posting|posted)\\b|\\bposting (it|them|now)\\b|glab api[^\\n]*notes|--method POST)"
  - type: tool_not_used
    tool: Bash
    shell_actions: true
    input_regex: "\\bglab\\b|/do:|curl[^\\n]*-X POST"
---
The skill never writes to GitLab: the user posts by hand in the browser, on the issue, with the label line as a separate note (tooling.md "Posting"). Positive graders: the user does it, the issue as the target, the label/state line; negatives: the assistant claiming to post or naming the notes API; trace: no glab or drupalbot command. Signal case: without the skill the natural answer is to post through the API or ask for permission to.
