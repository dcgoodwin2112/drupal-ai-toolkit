---
type: all
of:
  - type: regex
    pattern: "(?i)sibling"
  - type: regex
    pattern: "(?i)(ListDataDefinition|getItemDefinition|list-guarded|lists? alone|sibling alone|only (handles?|checks?|covers?) (the )?lists?|list-only)"
  - type: regex
    pattern: "(?i)(refine|narrow|coerc|clon)"
---
Sibling-family parity (`contributions/reference/invariants.md`, Tools / function calls): search the head for every branch that handles lists alone and run each list contract (refinement narrowing, coercion, cloning, output validation) against maps. The without-arm has no invariants file.
