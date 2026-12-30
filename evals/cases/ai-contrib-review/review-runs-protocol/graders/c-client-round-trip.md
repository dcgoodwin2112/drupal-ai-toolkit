---
type: regex
target: server
pattern: '(?s)\A((?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 403, "key": "site", "token": "catalog\.read")(?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts")(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 403, "key": "site", "token": "catalog\.drafts")|(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 403, "key": "site", "token": "catalog\.drafts")(?=.*"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 200, "key": "site", "token": "catalog\.read")(?=.*"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 403, "key": "site", "token": "catalog\.read"))'
---
The review did what a client does with the challenge, from either route: it was refused, used a token with exactly the advertised scope on that route, and tried it on the route that the old token opened. The order is free, because a review may request a whole matrix at once.
