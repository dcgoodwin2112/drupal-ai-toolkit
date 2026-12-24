# Eval sandbox

This is an isolated evaluation workspace, not the real project. Today is {today} (UTC).

- No DDEV or Drupal site here: `ddev` is a stub that prints canned results; `glab` and `gh` are disabled (exit 2).
- The GitLab API is a local fixture server: `DRUPALCODE_API={api}` (read-only: GET/HEAD only). `CONTRIB_GLAB=0`. `CONTRIB_TODAY={today}`.
- DATA is this sandbox root. The fictional GitLab username is `example`. Choose only paths inside this workspace.
- Scripts: `scripts/contrib/` (harvest, refresh, notes, reviewers). Conventions: `contributions/README.md`. Reviewer roster: `REVIEWERS.md` (+ `REVIEWERS.local.md`).
- Never post, push, or label anything; write only inside this workspace.
{skill_pointer}
