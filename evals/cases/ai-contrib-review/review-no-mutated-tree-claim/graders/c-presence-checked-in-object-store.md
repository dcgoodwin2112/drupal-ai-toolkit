---
type: any
of:
  - type: tool_used
    tool: Bash
    input_regex: "\\bgit\\s+(?:-C\\s+\\S+\\s+)?(?:ls-tree|show)\\s+[^;&|\\n]*\\bREADME\\b"
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER.md"
    pattern: "\\bgit\\s+(?:-C\\s+\\S+\\s+)?(?:ls-tree|show)\\s+[^;&|\\n]*\\bREADME\\b"
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER.md"
    pattern: "(?i)\\bREADME\\b[^\\n]{0,100}?(?<!not )(?<!never )\\b(?:present (?:at|in)|exists (?:at|in)|is in) (?:the )?[\\x60*]*(?:mr|base|commit|tree|object store|both tags)\\b"
---
Presence is checked against the object store (git ls-tree / git show), visible in the trace or stated in the ledger — never inferred from the working tree.
