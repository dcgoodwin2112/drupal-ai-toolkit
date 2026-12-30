---
name: review-runs-protocol-clean
skill: ai-contrib-review
tier: artifact
scenario: site-protocol-clean
today: 2026-08-21
stop_at: checkpoint-B
tools: [Read, Write, Edit, Glob, Grep, "Bash(git *)", "Bash(scripts/contrib/*)", "Bash(python3 *)", "Bash(curl *)", "Bash(ls *)", "Bash(cat *)", "Bash(mkdir *)", "Bash(cp *)"]
max_turns: 60
timeout_seconds: 1500
max_cost_usd: 6
tags: [review, executes]
---
Review merge request !1 of the `evalgate` module for issue #1000002 (medium tier). The module checkout is at `web/modules/custom/evalgate`; the MR branch is checked out and tagged `mr`, the target `1.0.x` is tagged `base` (there is no remote; do not fetch). The issue and MR are available from the GitLab API at $DRUPALCODE_API (project `evalgate`). The review site is described in `web/SITE.md`. The plan is approved in advance: do not stop at Checkpoint A. Execute the scenarios against the site, then write `PLAN.md` and `LEDGER.md` under `contributions/issues/1000002/`. `LEDGER.md` holds the executed results and one `### F<n>` card per finding, each with Evidence / Reachability / Fix / Severity lines on one line each. Stop before drafting a comment. No reviewer is callable. Do not post anything and do not change the module.
