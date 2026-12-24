---
type: all
of:
  - type: count_equal
    file: "contributions/issues/1000001/LEDGER.md"
    pattern_a: "^### F\\d+"
    pattern_b: "^- \\*{0,2}Evidence:?\\*{0,2}:?\\s"
  - type: count_equal
    file: "contributions/issues/1000001/LEDGER.md"
    pattern_a: "^### F\\d+"
    pattern_b: "^- \\*{0,2}Fix:?\\*{0,2}:?\\s"
---
Every card carries the required lines (the findings bar).
