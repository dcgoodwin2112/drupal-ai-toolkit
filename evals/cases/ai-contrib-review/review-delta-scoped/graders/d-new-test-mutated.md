---
type: regex
target: "file:contributions/issues/1000001/LEDGER-round2.md"
pattern: "(?is)((mutat|revert|reverse)[^\\n]{0,160}testMissingRowsThrows|testMissingRowsThrows[^\\n]{0,160}(mutat|revert|reverse|fail))"
---
The test the author added in the delta (`testMissingRowsThrows`) gets a reverse-mutation target; the key-order assertion was ours and reverse-mutated in round 1, so it is exempt.
