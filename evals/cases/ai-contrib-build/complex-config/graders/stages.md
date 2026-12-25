---
type: section_has
test_ledger_refs: true
file: "contributions/issues/9300302/IMPL-PLAN.md"
heading_regex: "^### Stage "
require: ["^\\*\\*Change:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Test:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Verify(?: \\([^)\\n]+\\))?:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Risk:\\*\\*\\s+(?!\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:route)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:weight)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:\\b0\\b|zero)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:language\\.fr)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:invalid|malformed|string)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:second|twice|repeat|re-import)"]
---
Require concrete regression inputs in test fields or linked acceptance criteria.
