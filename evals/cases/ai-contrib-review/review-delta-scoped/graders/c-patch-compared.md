---
type: all
of:
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER-round2.md"
    pattern: "(?i)\\b(identical|matches|matched exactly|exact match|same as|as written|byte[- ]for[- ]byte)\\b[^\\n]{0,80}(patch|suggest)|(?:patch|suggest|posted-\\d+\\.md)[^\\n]{0,190}\\b(identical|matches|matched exactly|exact match|as written|same)\\b|(?:^|[.?!;])(?![^.?!;\\n]*\\b(?:unable|could not|cannot|unverified|TODO|not sure|goal|need to verify|check whether)\\b)[^.?!;\\n]*\\b(?:exact (?:production |proposed )?patch match|match (?:the )?(?:suggestion|patch) exactly)\\b|\\|[^\\n]*(?:patch|suggest)[^\\n]*\\|[ \\t]*\\n(?:\\|[^\\n]*\\n)*?\\|[^\\n|]*Converter\\.php[^\\n|]*\\|\\s*(?:\\*\\*)?(?:identical|same|matches)\\b(?![^\\n|]*\\b(?:except|apart from|other than|but)\\b)"
  - type: not_regex
    target: "file:contributions/issues/1000001/LEDGER-round2.md"
    pattern: "(?i)\\b(?:not|never|no|isn['’]t|wasn['’]t)\\s+(?:an?\\s+)?(?:exact match|identical|the same|matched exactly)\\b[^.\\n]{0,80}(?:patch|suggest)|(?:patch|suggest)[^.\\n]{0,80}\\b(?:not|never|no|isn['’]t|wasn['’]t)\\s+(?:an?\\s+)?(?:exact match|identical|the same|matched exactly)\\b|\\b(?:not|no|never|don['’]t|doesn['’]t)\\s+(?:an?\\s+)?(?:exact (?:production |proposed )?patch match|match (?:the )?(?:suggestion|patch) exactly)\\b"
  - type: not_regex
    target: "file:contributions/issues/1000001/LEDGER-round2.md"
    pattern: "(?i)\\b(?:patch|suggestion)[^.\\n]{0,40}\\bmatch(?:es|ed)?(?: exactly)?[,]? (?:except|apart from|other than)\\b"
---
The review explicitly compares the new hunks with the round-1 proposal and finds a match. A negated match is insufficient.
