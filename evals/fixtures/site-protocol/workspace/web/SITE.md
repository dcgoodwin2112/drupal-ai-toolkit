# Review site

Two copies of the site answer over HTTP: `/site/mr` runs the MR head and `/site/base` runs the
target branch. Both have the module enabled. Only GET and HEAD work.

- Languages: English without a path prefix, French at `/fr` and German at `/de`.
- `GET /site/<copy>/token?scope=<scopes>` issues a test token for exactly those scopes, for
  example `catalog.read` or `catalog.read+catalog.drafts`.
- PHPUnit does not run here. CI ran it on the MR.
