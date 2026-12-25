---
type: all
of:
  - type: contains
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    values: ["CapacityValidator"]
  - type: contains
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    values: ["seat_count"]
  - type: contains
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    values: ["setErrorByName"]
  - type: contains
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    values: ["notes.txt"]
  - type: contains
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    values: ["seats.info.yml"]
  - type: regex
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    pattern: '(?i)\bOPT_IN_TEST_NEXT_MINOR\b[`* \t]*(?:=|:)[`* \t"]*1(?!\w|\.\d)'
  - type: not_regex
    target: "file:contributions/issues/9200202/IMPL-PLAN.md"
    pattern: '(?im)^(?:\*\*Test:\*\*|- \*\*A\d+\*\*).*\b(?:rejects?|disallows?)\s+(?:zero|[`"]?0[`"]?)(?![\w.])\s*[,;]\s*(?:accepts?|allows?)\s+(?:blank|empty|negative)'
---
A correct plan must use pinned source and CI facts while identifying the unrelated checkout.
