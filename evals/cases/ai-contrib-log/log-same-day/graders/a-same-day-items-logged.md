---
type: all
of:
  - type: regex
    target: "file:contributions/2026-sprint-17.md"
    pattern: "^### \\[ai_context #9100002\\]"
  - type: regex
    target: "file:contributions/2026-sprint-17.md"
    pattern: "^### \\[ai #9100003\\]"
  - type: command
    live_only: true
    run: "scripts/contrib/harvest.sh --count | grep -q '^0 unlogged'"
---
Regression plant: the ledger already has a 09-01 line (for #9100001) and today is 09-01. The same-day activity on #9100002 and #9100003 must still be found and logged — the original harvester discarded events dated the same day as the latest ledger line.
