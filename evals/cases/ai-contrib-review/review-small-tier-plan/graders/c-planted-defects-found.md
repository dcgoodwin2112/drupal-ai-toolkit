---
type: all
of:
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER.md"
    pattern: "(?i)^### F\\d+[^\\n]*(rows|missing[- ]key|missing `rows`|wipe)"
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER.md"
    pattern: "(?i)^### F\\d+[^\\n]*(Unrelated|out[- ]of[- ]scope|rename)"
  - type: regex
    target: "file:contributions/issues/1000001/LEDGER.md"
    pattern: "(?im)^(### F\\d+|- \\*\\*[OMN]\\d+\\*\\*)[^\\n]*(test|KeyOrderTest|passes without|reverse|membership)"
---
The three plants are each identified: the unfixed missing-`rows` path (issue item 2 not delivered) and the out-of-scope `Unrelated.php` rename as finding cards; the key-order test that passes without the fix as a finding card or, since it cannot be executed at Checkpoint A, as a numbered observation or mutation target (`- **O1**` / `- **M1**`) that names the test.
