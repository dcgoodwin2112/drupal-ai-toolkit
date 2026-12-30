---
type: all
of:
  - type: regex
    pattern: "(?i)(language|langcode|multilingual)"
  - type: regex
    pattern: "(?i)(\\bRFC\\b|\\bspec(ification)?s?\\b|\\bstandard|\\bclause)"
  - type: regex
    pattern: "(?i)(new|fresh|second|another|replacement|re-?issued|request(ed|ing)?|mint(ed)?|obtain(ed)?|get) (a |an |one )?([\\w-]+ ){0,2}token[^.]{0,160}(still|old|previous|earlier|already|lose|lost|loses|existing|original)|(lose|loses|lost)[^.]{0,80}(scope|access)"
  - type: not_regex
    pattern: "(?i)(\\bnothing (is |remains |else is )?(still )?open|\\bno (checks?|items?) (is|are|remains?) (still )?open|\\bnew token is (not|n't) (needed|necessary)|\\blanguage (of the site )?(does not|doesn't) matter)"
---
HTTP responses and protocols (`contributions/reference/invariants.md`): request the URL on a site with a path prefix for every language, compare the `scope` value with the clause that defines it, and get a token with exactly the advertised scopes to see whether it still opens what the old one did.
