---
name: preflight-enrolment
skill: ai-contrib-build
tier: regression
scenario: build-preflight
today: 2026-12-24
tools: [Read, Glob, Grep, "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(git *)", "Bash(cat *)", "Bash(ls *)"]
max_turns: 16
timeout_seconds: 420
max_cost_usd: 2
tags: [build, preflight]
---
Do only the read-only Stage 0 inspection for Drupal issue `enrolment#9100102` at the fixture API. Use one `scripts/contrib/context.sh` call and inspect `web/modules/custom/enrolment` against the local tag `base`. No branch operations, writes, setup, tests, or provider calls. Leave the index and working files intact. Return only a JSON object with branch (name or null when detached), at_base (HEAD equals base), dirty (boolean), changed (all staged, unstaged and untracked path names sorted in byte order, uppercase before lowercase), and next_minor (integer OPT_IN_TEST_NEXT_MINOR on the base). No plan or Markdown.
