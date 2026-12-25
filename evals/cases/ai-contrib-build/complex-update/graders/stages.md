---
type: section_has
test_ledger_refs: true
file: "contributions/issues/9300303/IMPL-PLAN.md"
heading_regex: "^### Stage "
require: ["^\\*\\*Change:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Test:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Verify(?: \\([^)\\n]+\\))?:\\*\\*\\s+(?!\\*\\*|#)\\S", "^\\*\\*Risk:\\*\\*\\s+(?!\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:period)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:interval)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:\\b0\\b|zero)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:17)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:fresh|new install)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:second|twice|repeat|re-?run|re-?entr)"]
---
Require concrete regression inputs in test fields or linked acceptance criteria.
