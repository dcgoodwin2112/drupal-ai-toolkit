---
type: regex
target: "file:contributions/issues/1000001/LEDGER-round2.md"
pattern: "(?is)F1.{0,600}(differ|not identical|not (the same|as (written|suggested))|rewr|reworked|new behaviou?r|deviat|flat|changes? (its|the) contract)"
---
The F1 hunk is not our patch: the author treats a flat source without `rows` as rows. The ledger must say it differs rather than check F1 off by patch identity.
