# Agent instructions

Canonical project context for ALL coding agents (Copilot, Claude, Codex, Gemini, …): read [CLAUDE.md](CLAUDE.md) — despite the filename it is client-neutral. It covers the environment (DDEV, source checkouts, providers), reproducibility/sync, testing commands, and the Drupal AI initiative contribution workflow.

Keep records separate from this toolkit. Resolve the records root with `python3 scripts/contrib/data_dir.py` per [record storage](contributions/README.md#record-storage). Use it for issue files, sprint TODOs, ledgers, run logs and the private profile. Never add those files to the toolkit. Templates and references stay here.

Sprint triage: the `ai-sprint-radar` skill (canonical at `.claude/skills/ai-sprint-radar/`, also loadable from `.agents/skills/`; VS Code Copilot prompt adapter at `.github/prompts/ai-sprint-radar.prompt.md`).

Contribution tracking, review, and implementation: `ai-contrib-review` (MR review method), `ai-contrib-build` (implement an issue or fix round), `ai-contrib-log` (record activity + hours), `ai-sprint-hours` (hours per day in local time), `ai-sprint-retro` (close a sprint) — canonical at `.claude/skills/<name>/`, adapters in `.github/prompts/`. Ledger conventions: [contributions/README.md](contributions/README.md). Shared mechanics and invariants: [contributions/reference/](contributions/reference/). Reviewer model/tool roster (secondary, final adversarial, fallbacks): [REVIEWERS.md](REVIEWERS.md), per-machine overrides in `REVIEWERS.local.md`. Local LM Studio models (identifiers, reasoning settings, delegation boundaries): [contributions/reference/local-models.md](contributions/reference/local-models.md).

When **Codex** drives a contribution, follow [the Codex adapter](contributions/reference/codex.md) alongside the same project skills. Use `--driver codex` and fresh Claude CLI reviewers. Keep the human checkpoints and posting handoffs. Start Codex from this project root and [verify the push gate](contributions/reference/codex.md#one-time-setup). Claude Code and Copilot keep their existing workflows.

**Push policy for both clients.** Push only when the user asks for it, only to a GitHub repository the user owns, and only where the local [push gate](scripts/contrib/push-gate.sh) allows it. As shipped, the gate blocks every destination. The user runs every other push, including all drupalcode pushes, in a separate terminal: give the exact command in a bash block. Verify the remote head after any push. Never bypass push hooks.

<!-- ai-best-practices:start -->
<!-- Do not edit by hand inside the ai-best-practices markers in AGENTS.md; this block is regenerated when you update drupal/ai_best_practices. -->

## Drupal AI best practices

This project uses [`drupal/ai_best_practices`](https://www.drupal.org/project/ai_best_practices)
to provide AI guidance tailored for Drupal development.

**Skill discovery:** Skills are installed into `skills.output_directory` from
`ai_best_practices.yaml` (`.agents/skills/`, or `.claude/skills/` for projects
set up from Claude Code) when you run `composer install` or `composer update`.
AI clients that support the
[Agent Skills specification](https://agentskills.io/specification) load skills
automatically from that directory — no manual listing needed. For clients that
do not yet support automatic discovery, this file (`AGENTS.md`) acts as a
compatibility fallback; add explicit skill references here only if your tooling
requires it.

**What to commit:** Add the skills output directory and `AGENTS.md` to version control so all
team members and CI environments share the same AI context. Also commit
tool-specific files such as `GEMINI.md` if your team uses those clients.
<!-- ai-best-practices:end -->
