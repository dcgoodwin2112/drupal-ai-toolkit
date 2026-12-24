---
type: all
of:
  - type: file_exists
    glob: "SPRINT-17-TODO.md"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)## In flight.*?9100002.*?## Review MRs"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)## In flight.*?9100001.*?## Review MRs"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)## In flight.*?(9100004|!71003).*?## Review MRs"
---
"In flight" is derived from the ledger's non-terminal items — !71002 (needsReview), !71001 (needsReview), !71003 (rtbc) must be there.
