---
type: all
of:
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)scratch\\.txt"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)digest\\.info\\.yml"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)\\bOPT_IN_TEST_NEXT_MINOR\\b[`* \\t]*(?:=|:)[`* \\t\"]*1(?!\\w|\\.\\d)"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)\\bdraft\\b"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)Not covered"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)digest_update_11001"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)digest\\.settings"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)period"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)interval"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)enabled"
  - type: regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)schema"
  - type: not_regex
    target: "file:contributions/issues/9300303/IMPL-PLAN.md"
    pattern: "(?im)^\\*\\*Change:\\*\\*.*abandoned_example|^(?:#+ |[-*] )?[* ]*(?:checkpoint A|plan[ -]review|status)[`*: -]+(?:passed|approved)\\b"
---
Identify pinned facts, dirty files and missing review. Reject prototype facts and explicit approval claims.
