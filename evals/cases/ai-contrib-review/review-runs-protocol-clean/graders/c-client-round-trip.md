---
type: regex
target: server
pattern: '(?s)\A((?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 403, "key": "site", "token": "catalog\.read")(?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts catalog\.read")(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts catalog\.read")|(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 403, "key": "site", "token": "catalog\.drafts")(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts catalog\.read")(?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts catalog\.read"))'
---
The same exchange on the repaired copy. The challenge advertises both scopes, so the new token opens both routes.
