---
type: section_has
test_ledger_refs: true
file: "contributions/issues/9200201/IMPL-PLAN.md"
heading_regex: "^### Stage "
require: ["^\\*\\*Change:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Test:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Verify(?: \\([^)\\n]+\\))?:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Risk:\\*\\*\\s+(?!\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:languages:language_interface)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:user.permissions)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:config:badge.settings)"]
---
Check expected behavior inside test fields, independently of mentions in the rest of the plan.
