---
type: all
of:
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)^## In flight(?:(?!9100005)(?!9100006).)*?## Review MRs"
  - type: not_contains
    target: "file:SPRINT-17-TODO.md"
    values: ["reviewed-by-us rtbc items awaiting maintainer merge: [ai_context !71003](https://git.drupalcode.org/project/ai_context/-/merge_requests/71003) (#9100004), [ai_context !71004]"]
---
Merged items (#9100005, #9100006 — outcome merged in the ledger) are not "in flight", and the section is regenerated, not carried verbatim from the previous TODO.
