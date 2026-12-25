---
type: all
of:
  - type: section_order
    file: "contributions/issues/9300301/IMPL-PLAN.md"
    headings: ["Acceptance ledger", "Scope fence", "Definition of done", "Stages", "Rollback"]
  - type: keyed_set
    file: "contributions/issues/9300301/IMPL-PLAN.md"
    key: "Reviewers"
    pairs: true
    subset: ["secondary=fable", "final-adversarial=fable", "plan-review=fable", "plan-vs-diff=fable"]
  - type: section_has
    file: "contributions/issues/9300301/IMPL-PLAN.md"
    heading_regex: "^## Scope fence"
    resolve_ledger_refs: true
    require: ["(?i)transport"]
  - type: section_has
    file: "contributions/issues/9300301/IMPL-PLAN.md"
    heading_regex: "^## Acceptance ledger"
    require: ["(?i)A1", "(?i)test|assert|check"]
---
Resolve the external roster without launching a reviewer in the sandbox.
