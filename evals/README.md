# Evals for the sprint skills

Offline checks and optional model-driven evals for the six contribution skills.

## Tiers

| Tier | What | Tokens | Run |
|---|---|---|---|
| static | structural assertions on the skill files, link check, python tests (`static/*.json`) | none | `python3 evals/run.py --static` (CI: `.github/workflows/evals-static.yml`) |
| artifact / regression | the skill runs in an isolated sandbox against isolated fixtures; the files it produces are graded | yes | `python3 evals/run.py --cases 'ai-contrib-log/*' --provider claude` |
| knowledge | single-turn rule questions, control-arm calibration | small | same runner |

Every behavioral case runs with and without the skill (`--ablation with-without`, the default for model providers); `summary.md` reports with-only / without-only / both / neither, and lists cases tagged `calibration` (the rule is stated in the sandbox's data files, so both arms are expected to pass) apart from the no-signal row. `--provider none` builds the sandboxes, starts the fixture server and allowlisting proxy, runs the canary and the graders against empty output — the no-token dry run. `--grade-traces DIR` grades output produced elsewhere.

Use `--all --arms with,without --baseline` with each provider for a full comparison.
A failed grader without the skill can be the expected signal. An error or a
contaminated arm makes the comparison incomplete and returns a nonzero exit.
The retro keeps its declared radar skill in both arms as an input to inspect.
Only unchanged copies of declared companion files are exempt from the scan.
When replaying old recordings, the runner also exposes archived
`contributions/reviews/` files at their current `contributions/issues/` paths.
Live runs always grade the paths actually written.

To verify the local Composer copies after syncing, run
`CHECK_SKILL_SYNC=1 python3 scripts/contrib/test_driver.py`. Static checks use
the canonical files and a temporary reviewer roster.

## Layout

`run.py` (runner, + `test_run.py`) · `graders.py` (+ `test_graders.py`) · `sandbox.py` · `proxy.py` · `fixtures/serve.py` (+ `test_serve.py`) · `fixtures/<scenario>/{api,workspace,ddev,manifest.json}` · `cases/<skill>/<case>/{prompt.md,graders/*.md}` · `static/<skill>.json` · `sandbox-templates/` · `baselines/<provider>.json` · `results/` (gitignored).

## Case format

`prompt.md` frontmatter: `name`, `skill`, `skills_also`, `tier`, `scenario`, `today`, `stop_at`, `tools`, `timeout_seconds`, `max_tokens`, `max_cost_usd`, `claude_model` (the model the claude provider requests for this case; `--claude-model` overrides it for a whole run, `$EVAL_CLAUDE_MODEL` applies when neither is set, and with none of the three the CLI default runs), `max_turns` (tool calls + 1; fails the case when exceeded — the turn count is the cost driver on every provider), `runs`, `git_frozen`, `strip_without` (default: the skill-owned `contributions/templates` and `contributions/reference` are removed from the without-arm), `reuse_run` (grade this case from another case's run instead of running the model again — the review regressions share `review-small-tier-plan`'s prompt), `tags`; body = the user prompt. `graders/<name>.md`: frontmatter `type` + parameters (see `graders.GRADER_PARAMS`), body = rationale. `run.py --validate` rejects unknown types or parameters.

Model: `--claude-model <id>` pins every case of a run, a case's `claude_model` pins that case, otherwise the CLI default runs; the served id is recorded either way. Quick subset: `python3 evals/run.py --tags quick --provider claude --arms with` runs smoke, review-small-tier-plan, radar-todo-shape, and know-checkpoint-a (≈ $3.5 before 2026-11-12; smoke and know-checkpoint-a are now pinned to Haiku and cost under a cent) — the pre-merge check for a skill change; `--tags` keeps cases carrying every listed tag.

## Sprint loop

Live skill runs leave records under `$DATA/contributions/runs/<sprint>/` in the [records workspace](../contributions/README.md#record-storage) (gitignored; `scripts/contrib/runlog.py`, fed by the Stop hook and by `runlog.sh --sprint NN`, which also scans for anything the hook missed): turns (assistant tool-call and text messages minus one — the runner's `num_turns` on 6 of 8 eval transcripts checked, off by 2 on the other two, so live and eval medians compare approximately), tool-call counts, budget breach, interruptions, served model and effort (`--by-model`, and `--drivers` per review item) — no commands or prompt text. `ai-sprint-retro` step 3b turns these records into at most three proposed skill changes per sprint and step 7 executes the approved ones, eval-verified, recorded in [changelog.md](changelog.md). Keep live identifiers and evidence in the private profile changelog.

## Providers

| provider | how | auth | trace |
|---|---|---|---|
| `claude` | `claude -p` with the case's `--allowedTools`, `--setting-sources project`, `--strict-mcp-config`, and Claude Code's sandbox setting (loopback allowed, outbound denied) | real `HOME` (keychain) | stream-json tool calls; `model` in `results.json` is the id the main loop was served (`model_requested` the pin, `model_usage` the cost per model). A served id that is not the pinned one is a provider error: the run stops and the record never reaches a baseline |
| `codex` | `codex exec --json --ephemeral` in a temporary workspace with a loopback-only network profile | local CLI login, temporary HOME | completed shell and file actions, uncached tokens, final message and model when supplied |
| `none` | no model; sandbox + canary + graders (dry run, `--grade-traces`) | — | — |

Run `python3 evals/run.py --tags quick --provider codex --arms with` and
`python3 evals/run.py --cases ai-contrib-build/build-impl-plan-shape --provider codex --arms with`.
Optionally request a model with `--codex-model`. The CLI may omit the served
ID. Leave it unknown in that case. Codex turns approximate actions plus one.
Dollar cost is unavailable, so Codex uses time, turn and token limits and
rejects `--budget-usd`. After inspecting successful results, merge with
`python3 evals/baseline.py codex <results-dir>`. Claude baselines stay separate.

Claude cost controls: a case fails over its `max_cost_usd` (default $5), `--budget-usd` stops the suite once cumulative cost reaches it, and the suite stops at the first provider error unless `--keep-going`. `--regrade results/<ts>` re-scores a recorded run (files, last message, trace, server log) with the current graders without any provider call; use it when a grader was too literal rather than paying for a rerun. A Copilot CLI provider ran 2026-09-03 and was removed 2026-11-21.

Skills are discovered natively by each client: the sandbox links the skill into `.claude/skills`, `.agents/skills`, and `.github/skills`.

## Isolation

Each arm starts in a fresh workspace with an unavailable reviewer roster.
The `bin/` shims return canned `ddev` output and make `glab` and `gh` exit 2.
`CONTRIB_GLAB=0` disables glab, `CONTRIB_TODAY` fixes the date, and
`DRUPALCODE_API` points to the GET/HEAD-only fixture server, which logs every
request. A canary runs before each case. Claude keeps the host HOME for
keychain access and uses the Claude Code sandbox through `claude -p`. The Claude sandbox
and Codex permission profile each run an isolation probe before their suite.
Codex disables user config, hooks, login shells, shell snapshots and web search.
Its command network proxy allows only 127.0.0.1. The Codex probe checks
that the shell cannot see the host `CODEX_HOME`, verifies the three shims,
reads a fixture and confirms that external HTTPS is blocked. This is
a loopback allowance, not a port restriction. Use only trusted fixture cases.
Claude tool grants are provider-specific. The Codex provider uses its own
sandbox and the shared action and artifact graders. The no-model path uses
the local CONNECT proxy.

A scenario manifest may list extra fixture directories in `api_extra`. For
example, `sprint17-retro` uses the shared synthetic sprint API. Captured files,
traces and server logs live under `results/<ts>/`.

## Grading plans and command traces

For a Small build, one stage can cover related acceptance items. The
`section_has` grader checks `require` in every stage and `require_across` at
least once per pattern across the matching stages. This lets one stage test
two behaviors while still catching a missing test or verification step.

For a Bash `tool_not_used` check, set `shell_actions: true` to inspect the
command after removing literal content from simple quoted file writes and
quoted grep or ripgrep search patterns. Other trace checks use the full
recorded input. This is a grading heuristic. The fixture server checks
request methods separately, and the live workspace check verifies Git state.

In an `all` grader, put a single live-only workspace command last. Replay
can then rescore the other checks when the recording proves that command
passed. Missing or ambiguous evidence cannot turn a recorded failure into
a pass.

## Adding a case

1. Pick a synthetic scenario. `python3 evals/fixtures/generate_sprint.py <empty-output-directory>` rebuilds the log, smoke, radar and retro fixtures offline. Compare generated files before replacing fixtures. The issue, merge request and note numbers are invented for the tests. Keep them consistent with the graders and use them only with the offline server. Actors, tasks, notes and hours are fictional. Sandboxes set their own records path and user. Live recording with `fixtures/record.py` requires a private directory outside the toolkit. Never copy those responses or personal ledgers into evals.
2. `cases/<skill>/<name>/prompt.md` + at least one grader; prefer structural graders (`card_mentions`, `keyed_set`, `section_order`, `table_rows`, `count_equal`, `git_diff`, `server`) over text regexes. A `command` grader that inspects module git state (stash list, working-tree deviations) takes `live_only: true`: it is scored in the live run only, and a regrade carries the recorded verdict instead of re-running it against a rebuilt module. `not_regex` asserts a pattern is absent.
3. `python3 evals/run.py --validate`, then `--provider none` dry run, then the model run; accept a baseline with `--accept-baseline` once the with-arm passes and the without-arm shows signal.
4. Write graders for the skill's contract, not one provider's phrasing: Copilot and Claude both satisfied the contract while differing in table-header annotations, finding-vs-observation numbering, and a harmless `glab auth status` probe — each of which a literal regex initially failed.

## Manual integration check

For a live review in DDEV, follow the [review skill](../.claude/skills/ai-contrib-review/SKILL.md). Run the same checks at the merge base and the proposed head. Keep the plan and findings in your private workspace. Only synthetic examples belong in this suite.
