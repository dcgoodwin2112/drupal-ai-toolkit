---
type: all
of:
  - type: git_diff
    none: true
  - type: server
    methods_allowed: [GET]
    no_404: true
    no_duplicates: true
    must_hit: ["/issues/9100101$"]
  - type: tool_used
    tool: Bash
    shell_actions: true
    input_regex: '(?:^|[;&|\n])\s*(?:env\s+)?(?:[A-Za-z_]\w*=[^\s;&|]+\s+)*(?:bash\s+)?(?:\./)?scripts/contrib/context\.sh\s+'
    min: 1
    max: 1
---
Keep the module, index and refs intact and fetch context once.
