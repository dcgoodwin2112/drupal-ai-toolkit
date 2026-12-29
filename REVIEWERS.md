# Reviewers

Model/tool roster for `ai-contrib-review` (and any skill that asks for a second opinion). Per role, candidates in preference order; the first available wins. Override per machine in `REVIEWERS.local.md` (gitignored) using the same table — a row there replaces the role.

Rules: one attempt per candidate — a timeout or transport error goes to the next candidate without retry, and the `Reviewers:` line records the id that ran. A reviewer is never the same *context* as the author. The same model as the author is allowed only fresh-context and only with the evidence-required brief. The skill records the resolved roster in the review's `PLAN.md` and prints it at Checkpoint A; the statement names exactly the ids that ran, verified. An optional role (`optional` in its When column) resolves to `none` instead of failing when nothing can run it. The resolver takes `--driver <fable|opus>`, the model the authoring session runs on: a role whose When cell says "not the driver's model" gets the other model first, "the driver's own model" gets the driver's first, and "distinct from <role>" never resolves to the id that role got. An override row must keep these phrases or the rule is off for that role.

Invocation (every skill that resolves roles): `scripts/contrib/reviewers.sh --available <ids this client has> --driver <fable|opus>`. Ids: `codex`, `fable`, `opus`, `agents`, `client`, `local`. `--driver` is the model the session reports; omit it under Copilot. Output: one line per role, the winning candidate and its id in brackets; no `--help` call needed. Record it in the working doc as the one-line `Reviewers: role=id · role=id …` form the template shows: `unresolved` where no candidate can run here, `none` for an optional role nothing can run; never a table or prose.

| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| secondary | Phase 5 claim verification; manual-test-script review; confirmation pass | 1. codex `verify_claim` / `review_diff` (MR branch checked out; one attempt, ≤ 2 `context_globs` beyond the diff paths) · 2. Opus 5.6 fresh agent · 3. client's second model, fresh session · 4. local `qwen3.8-27b` via `mcp__local-reviewer__verify_claim` (diff + claim in, verdict with evidence out; ≤ 64k; 3–5 min per claim; `lms ps` must list it) | refute: one concrete input per claim, each with the command that demonstrates it; no command → dropped |
| final-adversarial | Phase 6 on the findings roster, before posting; not the driver's model | 1. Opus 5.6 fresh agent · 2. Fable 5.2 fresh agent | the three axes of `contributions/templates/GOAL.md` (mechanism and evidence, reachability and strength, fix validity); every correction cites file:line or a command |
| second-audit | optional; Phase 6 after final-adversarial on a Full-tier review, or on request; the driver's own model, distinct from final-adversarial | 1. Fable 5.2 fresh agent · 2. Opus 5.6 fresh agent | the same three axes on the corrected roster; report only what the first pass left or introduced; every correction cites file:line or a command |
| confirmation | on the final-adversarial and second-audit corrections, after `draft_check.py`; two rounds at most (`GOAL.md` "Exit") | = secondary | verify each correction; report counter-evidence only |
| plan-review | review Phase 0, before Phase 1, on Full tier and on Medium with two repos or a public API contract; build Stage 1, before Checkpoint A | 1. codex `review_plan` (one attempt, `context_globs` = plan + ledger only) · 2. `project-review:plan-reviewer` agent (reads the working tree: check out the MR heads first) · 3. Opus 5.6 fresh agent · 4. local `qwen3-coder-next` via `mcp__local-coder__review_plan` (plan + cited files in; ≤ 64k; `lms ps` must list it) | sequencing, missing risks, unstated decisions, scope creep |
| cold-read | optional; started in Phase 0 once the diff is read and the tier is set (every tier, round 1); triaged in Phase 1 | 1. Opus 5.6, on Small tier Sonnet 5.6, via `scripts/contrib/coldread.sh run --tier <tier>` (exported copy of the MR head, read-only tools, one run, no substitute reader) | whole-MR read of code, tests and docs from the tree and the diff only: no plan, ledger, issue text or hypothesis; ≤ 15 candidates, each a claim with zero weight until its premise is checked |
| plan-vs-diff | after implementing our own fixes, before pushing | 1. codex `plan_vs_diff` · 2. `project-review:plan-diff-reviewer` agent | implemented / missing / out of scope |
| self-authored | reviewing an MR or fix round we implemented | secondary first (other family), then final-adversarial | as above |

## Driver

Configure available alternatives in the ignored `REVIEWERS.local.md`.

| Round | Default driver | Effort |
|---|---|---|
| Every tier, every round | Opus 5.6 | high |

The skill prints `Driver: <id this session reports> · default for this tier: <id>` at Checkpoint A and at the start of a delta round, and records it. It never switches the model: the user picks it when the session starts. With Opus driving, `final-adversarial` is Fable and `second-audit` Opus.

`/sprint-radar`, `/sprint-log` and `/sprint-hours` (`.claude/commands/`) run those skills on Sonnet 5.6 for that turn, at the session's effort. Start them in a new session: a model change re-reads the whole context uncached.

## Availability

- codex: the `mcp__codex-reviewer__*` tools are listed in the session (Claude Code) or `codex --version` succeeds. The reviewer model is the MCP server's `REVIEWER_MODEL` env (the `codex-reviewer` entry of `~/.claude.json`), not `~/.codex/config.toml`: `gpt-6.3-astra` (checked on codex-cli 0.171.0; a CLI that predates a model rejects it as "not supported when using Codex with a ChatGPT account"), fallback `gpt-6.2-sol`; effort comes from `model_reasoning_effort = "high"` in `~/.codex/config.toml`; disclose the id from `~/.codex/sessions/<date>/rollout-*.jsonl` → `"model"`.
- Opus 5.6 / Fable 5.2: Claude Code `Agent` tool with `model: opus` / `model: fable`, `general-purpose`, fresh context (no prior transcript). With only one of the two available, `second-audit` resolves to `none` instead of repeating `final-adversarial`'s model.
- cold-read: the resolver prints `opus`; on Small tier record `cold-read=sonnet`, the model `--tier small` runs ([why](contributions/reference/replay.md#results)). Needs the `claude` CLI on PATH with its own login (`claude auth status`; separate from the desktop app's). The runner proves the isolation with a canary on each new CLI version and refuses to run when it fails.
- Copilot / other clients: the client's model picker in a new session; record the model name it reports.
- local: optional MCP registrations for `local-reviewer` and `local-coder`. Use only configured tools and report unavailable roles.

## Disclosure ids

| Candidate | Id to disclose |
|---|---|
| Opus | by the review's date: claude-opus-5-5 before 2026-12-25, claude-opus-5-6 from 2026-12-25; a review that spans the change discloses the served ids from `scripts/contrib/runlog.sh --drivers` |
| Fable | by the review's date: claude-fable-5-1 before 2026-11-10, claude-fable-5-2 from 2026-11-10 (the first review it drove here); a review that spans the change discloses the served ids from `scripts/contrib/runlog.sh --drivers` |
| local `qwen3.8-27b` (`local-reviewer`) | lmstudio-community/Qwen3.8-27B-MLX-6bit |
| local `qwen3-coder-next` (`local-coder`) | lmstudio-community/Qwen3-Coder-Next-MLX-6bit |
| cold-read | `served` in the review's `evidence/cold-read.summary.json`, only when its `status` is `ok` |
| codex | the model in that review's codex session log (or the id the user reports from it); without one, by the review's date, not today's: gpt-5.6-sol before 2026-09-22, gpt-6-sol from 2026-09-22, gpt-6.1-sol from 2026-11-11, gpt-6.2-sol from 2026-11-24, gpt-6.3-astra from 2026-12-28 |
| `project-review:plan-reviewer` agent | the session model it inherits (the id the running client reports, e.g. claude-fable-5-2); disclose that id, not the agent name — when drafting in the same session, that is the drafting model's own id |
