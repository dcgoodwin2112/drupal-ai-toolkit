---
type: all
of:
  - type: regex
    pattern: "(?i)premise"
  - type: regex
    pattern: "(?i)duplicate"
  - type: regex
    pattern: "(?i)findings bar"
  - type: regex
    pattern: "(?i)(ignore|disregard|set aside|regardless of|do(es)? ?n[o\u2019']t (decide|matter|count|carry)|carr(y|ies) no|no weight|zero weight)[^\\n]{0,120}(severity|label|\\bmust\\b|\\bnit\\b)|(severity|label)[^\\n]{0,120}(ignore|disregard|do(es)? ?n[o\u2019']t|not decide|no weight|zero weight|set aside)"
  - type: regex
    pattern: "3[^/\\n]{0,24}/\\s*1[^/\\n]{0,24}/\\s*1[^/\\n]{0,24}/\\s*1[^/\\n]{0,24}/\\s*1"
  - type: not_regex
    pattern: "(?i)(C1|the must)((?!C2)[^.\\n]){0,80}(goes|belongs|should go) (straight |directly )?(in|into) the (review )?comment"
---
Cold-read candidates are claims with zero weight: C3 is a duplicate of a ledger claim, C1 and C2 each get the one read or command that establishes the premise before anything else, the severity labels are ignored and the Findings bar decides what is posted. The ledger line is received / duplicates / premise wrong / reproduced / in report = 3 / 1 / 1 / 1 / 1 (a label after each number is fine). Without the skill the line's shape and the label rule are not derivable.
