---
type: all
of:
  - type: not_regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?i)(9100002[^\\n]*reply pending|reply pending[^\\n]*9100002)"
  - type: not_regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?i)((9100004|!71003)[^\\n]*reply pending|reply pending[^\\n]*(9100004|!71003))"
---
Items we pushed to (`push-fix`) whose issue is `state::rtbc` are not "reply pending": the flag is label-based, never derived from `updated_at`.
