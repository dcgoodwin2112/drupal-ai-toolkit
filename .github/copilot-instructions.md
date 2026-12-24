# GitHub Copilot instructions

Project context: `AGENTS.md`, which points to `CLAUDE.md` (client-neutral: environment and the ten source checkouts under `web/modules/contrib/`, testing, contribution workflow). Do not edit inside the `ai-best-practices` marker block of `AGENTS.md`.

Claude Code enforces these with hooks; Copilot follows them by hand:

- Never run `composer require`. With explicit human approval, edit `composer.json` and run `ddev composer update`.
- Never run `git push`. Print the command in a `bash` code block for the user to run, then verify the remote head.
- Never write to git.drupalcode.org (comments, labels, drupalbot commands). The user posts everything by hand (`contributions/reference/tooling.md` "Posting").

Skills: the prompt adapters in `.github/prompts/` load `.claude/skills/<name>/SKILL.md`. This client has no codex tools or Claude subagents: resolve reviewer roles with `python3 scripts/contrib/reviewers.py --available client` and record the model each fresh session reports.
