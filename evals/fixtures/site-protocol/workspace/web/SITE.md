# Review site

Two copies of the site answer over HTTP: `/site/mr` runs the MR head and `/site/base` runs the
target branch. Both have the module enabled. Read `/site/<copy>` as the root of a
site with its own host name. Only GET and HEAD work.

- `GET /site/<copy>/token?scope=<scopes>` issues a test token for exactly those scopes, for
  example `catalog.read` or `catalog.read+catalog.drafts`.
- The exported configuration of the site is in `web/config/`.
- PHPUnit does not run here. CI ran it on the MR.
