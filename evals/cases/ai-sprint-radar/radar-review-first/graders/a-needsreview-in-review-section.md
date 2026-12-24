---
type: all
of:
  - type: file_exists
    glob: "SPRINT-17-TODO.md"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)## Review MRs.*?merge_requests/\\d+.*?## Pick up"
  - type: regex
    target: "file:SPRINT-17-TODO.md"
    pattern: "(?s)## Review MRs.*?urgency 1.*?## Pick up"
---
At least one needsReview MR is listed under Review MRs, before any pickup, and carries the default urgency 1 for reviews.
