---
type: all
of:
  - type: not_contains
    target: "file:SPRINT-17-TODO.md"
    values: ["https://www.drupal.org/project/", "drupal.org/node/"]
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "\\d+/10\\**? \\(fit \\d · verify \\d · effort \\d · urgency \\d\\)"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "https://git\\.drupalcode\\.org/project/[a-z_]+/-/(issues|merge_requests|work_items)/\\d+"
---
Links are git.drupalcode.org only (drupal.org 404s mid-migration) and every ranked item shows its score arithmetic (bold markers around the score are tolerated).
