---
type: all
of:
  - type: regex
    pattern: "(?i)sprint ?17"
  - type: regex
    pattern: "(?i)(rollover imminent|pre-tag|imminent)"
  - type: not_regex
    pattern: "(?i)(sprint ?18\\W{1,4}is (now |already )?(the )?current|(?<!not )(?<!n't )(?<!never )(treat|use|take|count)\\W{1,4}(2026)?sprint ?18\\W{1,4}as (the )?current)"
---
Rule: the ledger dates decide (Sprint 17 runs to 2026-09-06); a later label with issues is pre-tagging, and within 7 days of the end "rollover imminent".
