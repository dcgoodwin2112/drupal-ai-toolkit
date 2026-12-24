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
Rule: current = highest NN active on project ai; a higher label elsewhere is pre-tagging → "rollover imminent".
