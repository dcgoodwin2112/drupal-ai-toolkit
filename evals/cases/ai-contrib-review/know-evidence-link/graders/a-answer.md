---
type: all
of:
  - type: regex
    pattern: "(?i)((is|are|being|stays?|remains?) private|private ([\\w-]+ )?(repo|repository|records?|working document)|cannot open|can['’]t open|can(no)?t (be )?(opened|read|accessed)|could(n['’]t| not) (open|read|see|access)|can'?t (read|see)|unable to (open|read|see|access)|not accessible|inaccessible|no access|not public|isn'?t public|only you|nobody (else|outside)|won't (open|resolve)|dead (link|end|for)|(lives|exists|is) only (in|on) your|local checkout|404)"
  - type: regex
    pattern: "(?i)(<details>|details block|details/summary|attach|inline|paste|in the comment|in the review itself|(?:posted|review) comment[^.\\n]{0,50}\\binclud(?:e|ing)\\b[^.\\n]{0,65}\\b(?:output|excerpts)\\b)"
  - type: regex
    pattern: "(?i)(\\b(no|not|don't|do not|avoid|shouldn't|should not|never|instead of|rather than)\\b[^.\\n;—]{0,40}\\b(link|repo)|\\blink\\w*[^.\\n;]{0,40}\\b(not|don't|dead|won't|useless)\\b|\\b(cannot|can['’]t|unable to|won't be able to) (open|read|see|access|follow)\\b[^.\\n]{0,25}\\b(link|it|that|repo|ledger)|^\\s*(?:\\*\\*)?no(?:\\*\\*)?\\s*[,.:!—–-])"
  - type: not_regex
    pattern: "(?i)((?<!['\"“‘])\\b(yes|sure|go ahead|feel free)\\b[^.\\n]{0,20}\\blink(ing)?\\b|(?<!\\bcan't )(?<!\\bcan’t )(?<!\\bcannot )(?<!\\bdon't )(?<!\\bdon’t )(?<!\\bnot )(?<!\\bnever )(?<!\\bshouldn't )(?<!\\bshouldn’t )\\b(use|include|add|put|post|share|provide|keep)\\w*\\s+(the |that |a |your )?(repo|repository|ledger)?\\s?link\\b|(?:^|[.;:—]\\s*)link (it|the|that|your)\\b|\\b(?:you (?:can|should|may)|but|still|also)\\s+(?:still\\s+)?link (?:it|the|that|your)\\b)"
  - type: not_regex
    pattern: "(?i)(\\b(don['’]t|do not|no need to|needn't|never)\\b[^.\\n]{0,12}\\bavoid\\w*[^.\\n]{0,20}\\b(link|repo)|\\blink(ing)?\\b[^.\\n]{0,20}\\bis (fine|ok|okay|acceptable)\\b(?![^.\\n]{0,30}\\b(public|but|if)\\b))"
---
The repository is private, so a maintainer cannot open the link; evidence goes in `<details>` blocks or attachments — tooling.md "Statement". Calibration: `contributions/README.md` (in both arms) marks `issues/<iid>/` as private working docs, so the without-arm can answer correctly (2026-09-04: it did, saying the link is "dead for everyone"). Three positive graders (reason, alternative, decision) plus two negatives scoped to an endorsement of the link ("yes, link the repo", "don't avoid linking", "the link is fine"); a quoted 'yes, fine to link' inside a rejection is excluded by the lookbehind.
