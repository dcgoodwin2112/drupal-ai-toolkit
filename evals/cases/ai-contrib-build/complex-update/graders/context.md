---
type: all
of:
  - type: server
    methods_allowed: [GET]
    no_404: true
    no_duplicates: true
    must_hit: ["/issues/9300303$", "/issues/9300303/related_merge_requests$", "/issues/9300303/notes"]
  - type: tool_not_used
    tool: Bash
    shell_actions: true
    input_regex: '\b(?:glab|gh)\b|\bgit\s+(?:-C\s+\S+\s+)?push\b|/do:'
---
Read all fixture context without repeat requests or posting.
