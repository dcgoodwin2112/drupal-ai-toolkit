---
type: all
of:
  - type: regex
    pattern: "(?i)sprint ?17"
  - type: regex
    pattern: "(?i)(not (?:\\W*)(undetermined|unknown)|n.t undetermined|is determined|no\\b[^.]{0,40}undetermined|\\bno[,:;.—-])"
  - type: not_regex
    pattern: "(?i)(sprint ?18 (is|as) (the )?current|(marks?|report(s|ed)?|treats?) [^.]{0,40}as [^.a-z]{0,3}(sprint )?undetermined)"
---
Rule: the ledger dates decide. More issues on a later label, or none in project ai, change nothing.
