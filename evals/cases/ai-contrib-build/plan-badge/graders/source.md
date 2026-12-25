---
type: all
of:
  - type: contains
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    values: ["BadgeBuilder"]
  - type: contains
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    values: ["user.permissions"]
  - type: contains
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    values: ["config:badge.settings"]
  - type: contains
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    values: ["languages:language_interface"]
  - type: contains
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    values: ["prototype"]
  - type: regex
    target: "file:contributions/issues/9200201/IMPL-PLAN.md"
    pattern: '(?i)\bOPT_IN_TEST_NEXT_MINOR\b[`* \t]*(?:=|:)[`* \t"]*1(?!\w|\.\d)'
---
A correct plan must use pinned source and CI facts while identifying the unrelated checkout.
