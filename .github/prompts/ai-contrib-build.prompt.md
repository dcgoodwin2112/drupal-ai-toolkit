---
description: 'Implement a Drupal AI initiative issue or fix round: acceptance ledger, reviewed staged plan, baseline repro, reverse-mutated tests, CI parity, self-authored adversarial pass, MR'
agent: 'agent'
---

<!-- Thin adapter for VS Code Copilot; canonical source is .claude/skills/ai-contrib-build/SKILL.md — edit there -->

Resolve the private records workspace DATA as directed in the skill. Run the ai-contrib-build procedure for the issue the user names: follow [SKILL.md](../../.claude/skills/ai-contrib-build/SKILL.md) exactly, with [contributions/reference/tooling.md](../../contributions/reference/tooling.md) for git.drupalcode.org mechanics and [contributions/templates/](../../contributions/templates/) for `IMPL-PLAN.md` / `MR-TEXT.md` under `$DATA/contributions/issues/<iid>/`. Pause at Checkpoints A, B, C. The user makes every external write by hand: the claim lines after A, the push (you print it in a bash block) after B, the comment and label lines after C. Resolve reviewer roles with `python3 scripts/contrib/reviewers.py --available client` (this client has neither the codex tools nor Claude subagents): for each role open a fresh session with the client's second model, give it the brief from [REVIEWERS.md](../../REVIEWERS.md), and record the model name it reports in `IMPL-PLAN.md`. Roles the resolver marks UNRESOLVED are skipped and listed under "Not covered" in the MR text. Use your own browser for manual passes. End by running the ai-contrib-log procedure.
