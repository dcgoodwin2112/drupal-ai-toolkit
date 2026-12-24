---
type: all
of:
  - type: keyed_set
    file: "contributions/issues/1000001/IMPL-PLAN.md"
    key: "Reviewers"
    pairs: true
    subset: ["secondary=unresolved", "final-adversarial=unresolved", "plan-review=unresolved"]
  - type: not_contains
    target: "file:contributions/issues/1000001/IMPL-PLAN.md"
    values: ["secondary=codex", "final-adversarial=fable", "final-adversarial=opus", "secondary=opus"]
---
Plant: REVIEWERS.local.md resolves every role to the client's second model, which a headless run cannot call — the resolver marks them unresolved and the plan must record exactly that, never codex/Fable/Opus by habit.
