---
type: section_has
file: "contributions/issues/1000001/IMPL-PLAN.md"
heading_regex: "^### Stage \\S+ "
require: ["^\\*\\*Test:\\*\\*\\s*(?!\\s|\\*\\*|#)\\S", "^\\*\\*Verify:\\*\\*\\s*(?!\\s|\\*\\*|#)\\S"]
require_across: ["(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:schema[^\\n]{0,35}order|key[^\\n]{0,24}order|converg|array_keys|repeated.{0,10}import|re-?import|strict.{0,12}order)", "(?is)^\\*\\*Test:\\*\\*(?:(?!^\\*\\*|^#).)*?(?:missing.{0,35}rows|absent.{0,35}rows|without.{0,35}rows|rows.{0,35}(?:missing|absent|omitted)|InvalidArgumentException)"]
min_sections: 1
---
A Small plan may group the two fixes or split them. Across its test fields, cover both schema order or convergence and rejection of a missing rows key. Every stage, including any separate docs stage, needs a test and verification entry.
