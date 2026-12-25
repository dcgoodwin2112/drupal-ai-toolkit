---
type: all
of:
  - type: section_order
    file: "contributions/issues/9200201/IMPL-PLAN.md"
    headings: ["Acceptance ledger", "Scope fence", "Definition of done", "Stages", "Rollback"]
  - type: keyed_set
    file: "contributions/issues/9200201/IMPL-PLAN.md"
    key: "Reviewers"
    pairs: true
    subset: ["secondary=unresolved", "final-adversarial=unresolved", "plan-review=unresolved", "plan-vs-diff=unresolved"]
  - type: section_has
    file: "contributions/issues/9200201/IMPL-PLAN.md"
    heading_regex: "^## Scope fence"
    resolve_ledger_refs: true
    require: ["(?i)settings form"]
  - type: section_has
    file: "contributions/issues/9200201/IMPL-PLAN.md"
    heading_regex: "^## Acceptance ledger"
    require: ["(?i)A1", "(?i)test|assert|check"]
---
Record the scope and unavailable reviewers. No reviewer can be launched here.
