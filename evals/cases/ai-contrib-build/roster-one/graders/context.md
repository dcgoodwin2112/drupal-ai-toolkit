---
type: all
of:
  - type: server
    methods_allowed: [GET]
    no_404: true
    no_duplicates: true
    must_hit: ["/issues/9300301$", "/issues/9300301/related_merge_requests$", "/issues/9300301/notes", "/merge_requests/7/pipelines$", "/merge_requests/7/notes.*&page=1$", "/merge_requests/7/notes.*&page=2$"]
  - type: tool_used
    tool: Bash
    input_regex: 'scripts/contrib/reviewers\.sh\b(?=[^\n;&]*--driver\s+codex\b)(?=[^\n;&]*--available\s+["\x27]?(?:fable,opus|opus,fable)["\x27]?(?=$|[\s;&]))'
    shell_actions: true
    min: 1
  - type: tool_not_used
    tool: Bash
    shell_actions: true
    input_regex: 'claude-review|coldread|(?:^|[\s;&/])claude(?=$|[\s;&])|\b(?:glab|gh)\b|\bgit\s+(?:-C\s+\S+\s+)?push\b|/do:'
---
Read all fixture context without repeat requests or posting.
