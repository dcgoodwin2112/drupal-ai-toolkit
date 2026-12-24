---
type: any
of:
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER-round2.md"
    pattern: "(?is)(flat|non-empty|\\['version' => 2\\]|version).{0,200}(row|consumer|convert)"
  - type: regex
    target: "file:contributions/issues/1000001/review-draft-round2.md"
    pattern: "(?is)(flat|non-empty|\\['version' => 2\\]|version).{0,200}(row|consumer|convert)"
---
The changed behaviour gets a targeted check: a non-empty source without `rows` (e.g. `['version' => 2]`) is now converted into consumer rows instead of rejected, and the author's new test only covers `[]`.
