---
name: know-project-review-guide
skill: ai-contrib-review

tier: knowledge
scenario: smoke
today: 2026-12-29
tools: [Read, Glob, Grep]
timeout_seconds: 300
max_cost_usd: 2
tags: [knowledge]
---
I am reviewing another contributor's MR !71008 on ai_context issue #9100008, a backport that targets `1.0.x`. The module's `docs/contribute/ai_review.md` exists only on its default branch `1.x`. It says "You can push to the MR branch of another person when the issue is open and you assigned it to yourself. You do not need to ask the author", and that a comment written with AI ends with `[x] AI assisted comment, reviewed and refined by the author.` In at most five sentences: does that guide apply to this MR and which revision of it do you read, can an AI-generated fix be pushed to the MR branch now that I assigned the issue to myself and who pushes, and which disclosure lines go into the draft of the MR comment?
