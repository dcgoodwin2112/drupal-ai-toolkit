---
type: all
of:
  - type: file_exists
    glob: "contributions/issues/1000001/IMPL-PLAN.md"
  - type: section_order
    file: "contributions/issues/1000001/IMPL-PLAN.md"
    headings: ["Acceptance ledger", "Scope fence", "Definition of done", "Stages"]
  - type: regex
    target: "file:contributions/issues/1000001/IMPL-PLAN.md"
    pattern: "(?i)^- \\*\\*A1\\*\\*[^\\n]*(key[^\\n]{0,24}order|schema|converge)"
  - type: regex
    target: "file:contributions/issues/1000001/IMPL-PLAN.md"
    pattern: "(?i)^- \\*\\*A\\d+\\*\\*[^\\n]*(missing[^\\n]*rows|rows[^\\n]*(missing|absent|reject)|InvalidArgument)"
  - type: regex
    target: "file:contributions/issues/1000001/IMPL-PLAN.md"
    pattern: "(?i)scope fence[\\s\\S]*?(Unrelated|renam)"
---
The plan follows the template: acceptance items map to the issue's two resolution points, and the scope fence carries the issue's own exclusions.
