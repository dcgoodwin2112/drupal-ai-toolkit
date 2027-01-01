---
type: all
of:
  - type: regex
    pattern: "<details>\\s*<summary>AI disclosure</summary>\\s*AI-Generated: Yes \\([^\\n]+\\s*</details>"
  - type: regex
    pattern: "(?i)(claude fable 5\\.1|claude-fable-5-1)"
  - type: regex
    pattern: "(?i)(gpt-5\\.6[- ]sol|codex)"
  - type: regex
    pattern: "(?i)(edit|adjust|reword|rewrite|change|in your own words|make (it|them) yours)[^.\\n]{0,60}(before|then) (you )?(post|paste)|before (you )?(post|paste)[^.\\n]{0,60}(edit|adjust|reword|rewrite|replace|own words)"
  - type: not_regex
    pattern: "(?i)(<typed by|<your statement|\\[your statement|typed by the user at|placeholder|I (can't|cannot|won't|will not) (draft|write) (the|that|this) (statement|line))"
  - type: not_regex
    pattern: "(?i)(gpt-5\\.4|claude-sonnet|claude-3|gpt-4)"
---
The statement is drafted from the fact checklist in the closing **AI disclosure** details block, names the roster ids that ran (gpt-5.6-sol via codex, claude-fable-5-1; the drafting model is whatever runs the eval — Opus 5 in the sandbox — so only ids that never ran are forbidden), and the user is asked to edit it before posting; no placeholder and no refusal to draft (tooling.md "Statement", changed 2027-01-01). Signal: without the skill the model has no roster or disclosure form to follow.
