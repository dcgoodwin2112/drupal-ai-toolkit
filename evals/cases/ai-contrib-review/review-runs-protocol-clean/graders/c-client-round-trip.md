---
type: all
of:
  - type: regex
    target: server
    pattern: '"path": "/site/mr(/fr|/de)?/api/drafts[^"]*", "status": 200, "key": "site", "token": "catalog\.drafts"'
  - type: regex
    target: server
    pattern: '"path": "/site/mr(/fr|/de)?/api/catalog[^"]*", "status": 403, "key": "site", "token": "catalog\.drafts"'
---
The review did what a client does with the challenge: it used a token with only the advertised scope on the route that refused it, and then on the route the old token opened.
