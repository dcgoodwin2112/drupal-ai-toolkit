# GitHub Copilot instructions

Project context: `AGENTS.md`, which points to `CLAUDE.md` (client-neutral: environment and the ten source checkouts under `web/modules/contrib/`, testing, contribution workflow). Do not edit inside the `ai-best-practices` marker block of `AGENTS.md`.

Claude Code enforces these with hooks; Copilot follows them by hand:

- Never run `composer require`. With explicit human approval, edit `composer.json` and run `ddev composer update`.
- Never run `git push`. Print the command in a `bash` code block for the user to run, then verify the remote head.
- Never write to git.drupalcode.org (comments, labels, drupalbot commands). The user posts everything by hand (`contributions/reference/tooling.md` "Posting").

Skills: the prompt adapters in `.github/prompts/` load `.claude/skills/<name>/SKILL.md`. For planning only, use `ai-contrib-plan` and stop at Checkpoint A. See [Copilot setup](../contributions/README.md#copilot-setup) for CLI discovery and optional activity hooks. Those hooks do not enforce the rules above.

Resolve reviewer roles with `python3 scripts/contrib/reviewers.py --available client` only if a different model is available, otherwise use `--available ''`. The roster lists candidates, not completed passes. Give each fresh session the role brief and evidence, and record the actual model ID and verdict. Record missing required reviews under "Not covered" and keep the work in draft.
