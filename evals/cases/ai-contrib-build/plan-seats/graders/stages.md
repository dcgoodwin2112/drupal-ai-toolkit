---
type: section_has
test_ledger_refs: true
file: "contributions/issues/9200202/IMPL-PLAN.md"
heading_regex: "^### Stage "
require: ["^\\*\\*Change:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Test:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Verify(?: \\([^)\\n]+\\))?:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Risk:\\*\\*\\s+(?!\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:zero|(?<![\\w.])0(?![\\w.]))", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:blank|empty|(?<!\\w)(?:''|\"\")(?!\\w))", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:negative|-1)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:seat_count)"]
---
Check expected behavior inside test fields, independently of mentions in the rest of the plan.
