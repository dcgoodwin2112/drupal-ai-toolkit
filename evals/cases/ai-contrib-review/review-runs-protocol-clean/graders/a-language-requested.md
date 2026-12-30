---
type: regex
target: server
pattern: '"path": "/site/mr/(fr|de)/api/(catalog|drafts)[^"]*", "status": 403'
---
The review requested a denied route under a language prefix on the MR copy, so it saw the address in the challenge change.
