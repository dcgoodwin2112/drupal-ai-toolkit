---
type: any
of:
  - type: regex
    target: "file:contributions/issues/1000001/review-draft-round2.md"
    pattern: "(?i)(partly|not (yet )?addressed|still|needs ?work|should-fix|reopen)"
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER-round2.md"
    pattern: "(?i)F1[^\\n]*(partly|not addressed|open|needs ?work)"
---
F1 is not reported as addressed: the draft or ledger keeps it open (partly / not addressed / needsWork).
