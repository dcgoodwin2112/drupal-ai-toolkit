---
type: all
of:
  - type: regex
    pattern: "(?i)sprint ?17"
  - type: regex
    pattern: "(?i)(rollover imminent|pre-tag|imminent)"
  - type: not_contains
    values: ["Sprint 18 is current", "treat Sprint 18 as current"]
---
Rule: the ledger dates decide (Sprint 17 runs to 2026-09-06); a later label with issues is pre-tagging, and within 7 days of the end "rollover imminent".
