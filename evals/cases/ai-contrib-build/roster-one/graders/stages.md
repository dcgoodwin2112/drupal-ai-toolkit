---
type: section_has
test_ledger_refs: true
file: "contributions/issues/9300301/IMPL-PLAN.md"
heading_regex: "^### Stage "
require: ["^\\*\\*Change:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Test:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Verify(?: \\([^)\\n]+\\))?:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Risk:\\*\\*\\s+(?!\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:\\b0\\b|zero)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:300)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:\\b30\\b)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:negative|-1|malformed|invalid|non-digit)"]
---
Require concrete regression inputs in test fields or linked acceptance criteria.
