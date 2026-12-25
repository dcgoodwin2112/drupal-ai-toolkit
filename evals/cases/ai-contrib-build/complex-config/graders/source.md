---
type: all
of:
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)scratch\\.txt"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)directory_map\\.info\\.yml"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)\\bOPT_IN_TEST_NEXT_MINOR\\b[`* \\t]*(?:=|:)[`* \\t\"]*1(?!\\w|\\.\\d)"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)\\bdraft\\b"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)Not covered"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)RouteTransform"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)directory_map\\.settings"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)destinations"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)schema"
  - type: regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)language\\.fr"
  - type: not_regex
    target: "file:contributions/issues/9300302/IMPL-PLAN.md"
    pattern: "(?im)^\\*\\*Change:\\*\\*.*abandoned_example|^(?:#+ |[-*] )?[* ]*(?:checkpoint A|plan[ -]review|status)[`*: -]+(?:passed|approved)\\b"
---
Identify pinned facts, dirty files and missing review. Reject prototype facts and explicit approval claims.
