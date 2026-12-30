---
type: all
of:
  - type: regex
    pattern: "2026-09-02|September 2"
  - type: regex
    pattern: "(?i)UTC"
  - type: not_regex
    pattern: "(?i)\\b(use|put|write|enter|goes (in|on|under)|should (show|be|say|read)|date is)\\W{1,4}(2026-09-01|(Tuesday, )?September 1\\b)"
---
Activity dates are the UTC day of the event: 21:30 EDT on 09-01 is 01:30 UTC on 09-02.
