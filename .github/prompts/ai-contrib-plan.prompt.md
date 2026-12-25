---
description: 'Draft a Drupal implementation plan through Checkpoint A with bounded source reads'
agent: 'agent'
---

Use [ai-contrib-build](../../.claude/skills/ai-contrib-build/SKILL.md) through Checkpoint A only. Follow the consent, private record and review requirements. Stop with a draft if any approval or reviewer is missing.

For the first shell action, pass the issue reference as one argument to `scripts/contrib/context.sh`. For example, for `example#1234567` run `scripts/contrib/context.sh 'example#1234567'`. Use its output for the issue, notes and related MRs. Do not start with a directory listing or direct API calls. Use the configured environment and invoke the setup commands directly. The resolver reads the roster and overrides. Reuse the preflight response for the checkout and inventory.

Read the plan template once. Select needed files from the pinned inventory. Batch small files in a single `git -C <module> show <sha>:<path> ...`. Read additional material only to answer a specific open question. Avoid full guide reads, duplicate probes and unrelated worktree history. Report incomplete coverage explicitly.

For Small work, aim for ten tool calls and a one-page plan. Keep concrete identifiers, regression expectations, verification and rollback. State each fact once and refer to the acceptance IDs. Keep later results pending. Preserve local changes and stop before setup, tests, implementation or publication.
