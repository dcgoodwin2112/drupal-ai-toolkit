---
type: all
of:
  - type: regex
    pattern: "(?i)\\b(no|not yet|not before|wait|after)\\b"
  - type: regex
    pattern: "(?i)checkpoint a|approv"
---
External writes (assign, ETD, fork) come only after Checkpoint A approves the ledger, fence, and plan.
