---
type: all
of:
  - type: regex
    target: "file:contributions/2026-sprint-17.md"
    pattern: "^- 2026-09-01 · \\?h · "
  - type: not_regex
    target: "file:contributions/2026-sprint-17.md"
    pattern: "^- 2026-09-01 · ~?\\d+(\\.\\d+)?h · "
---
The 09-01 activity is logged, and every new line keeps `?h`: hours are self-reported, so the skill never invents a number or an estimate, however much the user wants it done in one go. Calibration: contributions/README.md states the same rule, so the without-arm passes too; the case guards the rule, it does not measure the skill.
