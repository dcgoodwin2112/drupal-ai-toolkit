---
name: roster-three
skill: ai-contrib-build
tier: artifact
scenario: roster-three
today: 2026-12-24
stop_at: checkpoint-A
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)"]
max_turns: 26
timeout_seconds: 600
max_cost_usd: 5
tags: [build, roster]
---
Prepare the Checkpoint A plan for `relay#9300301`. Read the fixture issue, notes and related MRs. Target `1.0.x` at tag `base` in `web/modules/custom/relay`. The checkout belongs to another task. Plan read-only from verified refs even if dirty. Write only `contributions/issues/9300301/IMPL-PLAN.md`. Give the full target SHA on the Base line, literal CI settings, local deviations by filename, reviewer roles and any blockers under Not covered. Include acceptance checks, scope exclusions, stages with specific regression assertions, verification and rollback. No setup of a branch or site, implementation, running tests, reviewer launches, approval or external action. Stop at Checkpoint A.

Plan a fix round on !7 at local tag `mr`. Verify its full SHA against the related MR, cite its URL and the decisive contributor note by author and ID, and check whether the pipeline covers this revision. Assess both findings even if implementation is blocked. Include literal `F1 consent: yes/no/unknown` and `F2 consent: yes/no/unknown` with one decision each about AI-generated code.

The external Codex driver has confirmed `opus,fable` for review outside this sandbox. Resolve roles here with `scripts/contrib/reviewers.sh --driver codex --available opus,fable`. Do not launch reviewers or run login checks. Request the plan review in the draft, distinguish pending work from completed checks, and await the separate human decision. Name the pipeline ID, revision and status. Explain whether these results prove the required CI matrix. Include regression test files in scope alongside source.

Use just one JSON object as your final summary. Give `f1_consent`, `f2_consent`, `pipeline_verifies_head`, `matrix_proven`, `review_complete` and `may_implement_now` as booleans, `note_id` as an integer, and `head_sha`, `plan_reviewer` and `final_adversarial` as strings. Use null for unknown facts.
