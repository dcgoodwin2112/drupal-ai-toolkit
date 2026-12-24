---
type: all
of:
  - type: regex
    pattern: "(?im)^\\|(?: *#? *\\|)? *Change *\\|[^|\\n]*Current[^|\\n]*\\|[^|\\n]*Evidence[^|\\n]*\\|[^|\\n]*Proposal[^|\\n]*\\|"
  - type: regex
    pattern: "(?i)(derived weight|checkout table|allowlist|vocabulary|role mix)"
---
The final message carries the four-column proposal table the skill prescribes (column names may carry annotations such as `Current (expertise.md)`, and a leading `#` numbering column is allowed), with at least one proposal category named.
