---
description: 'Sprint radar for the Drupal AI initiative: audit our queue, rank pickups/reviews, refresh the sprint TODO'
agent: 'agent'
---

<!-- Thin adapter for VS Code Copilot; canonical source is .claude/skills/ai-sprint-radar/SKILL.md — edit there, keep this pointer in sync -->

Resolve the private records workspace DATA as directed in the skill. Run the ai-sprint-radar procedure: follow [SKILL.md](../../.claude/skills/ai-sprint-radar/SKILL.md) exactly, using `$DATA/profile/expertise.md` for who we are and what to scan, and [queries.md](../../.claude/skills/ai-sprint-radar/reference/queries.md) for the GitLab query cookbook.

Output: the ranked report in chat, then regenerate `$DATA/SPRINT-<NN>-TODO.md` per SKILL.md steps 6–8.
