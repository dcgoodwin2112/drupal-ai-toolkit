# Driving a contribution from Codex

Start Codex at the project root. Use the same six skills, evidence standards,
checkpoints and human handoffs as in Claude Code. Read the project skill from
`.agents/skills/<name>/SKILL.md` or its canonical copy. After changing a skill
run `ddev composer drupal-ai skills-sync`. Open a new chat for discovery changes.

## One-time setup

Install and sign in to the Claude Code CLI on the host. Start Codex at the
outer repository, even when working on a module with its own Git checkout.
The user runs all pushes in a separate terminal. Give the exact command in a bash block, then verify the remote head after confirmation. Never bypass push hooks.

Resolve DATA per [record storage](../README.md#record-storage) and give Codex workspace access to the records directory for contribution work. Keep private records outside toolkit commits. In the examples below, `ISSUE` is `$DATA/contributions/issues/<iid>`.

1. Open `/hooks` in the Codex CLI at the project root. Review and trust
   **Checking the contribution push gate** and review the two Stop hooks
   separately. Project trust alone leaves new and changed hooks inactive.
   Check that the push hook is enabled and trusted after restarting Codex.
   [Codex records trust for each hook definition](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks).
2. Restart Codex after adding or changing [project rules](../../.codex/rules/push-gate.rules).
   Direct pushes are forbidden. The trusted command hook also checks for
   push commands with options such as `git -C path`.
3. After Composer installs the modules, run the following from the primary
   checkout. Repeat the install after adding or replacing a module checkout.

   ```bash
   python3 scripts/contrib/codex_push_gate.py --install
   python3 scripts/contrib/codex_push_gate.py
   ```

The installer copies a [Git hook](../../scripts/contrib/codex-pre-push) into
empty pre-push slots in the toolkit, the configured private Git checkout and source checkouts under
`web/modules/contrib`. It also upgrades exact copies of the previous project
hook. Custom hooks and custom hook directories stay untouched. Resolve any
`unchecked` entries before relying on the safeguard. The second command tests
Git dispatch offline for both SSH and HTTPS destinations. Expect
`protected` for each checkout. Check Codex hook trust separately.

Git may contact the remote before its pre-push hook runs. For processes with
a Codex thread, session or tool call ID, the fallback blocks all destinations. It depends on Git running hooks and inheriting those IDs.
Ordinary terminal pushes remain unaffected. Standalone Claude Code uses
the shared PreToolUse check.

## Sprint radar

When writing the sprint TODO, include each ranked item's score and arithmetic
in the same format as step 5 of the radar skill. Keep the existing sections
and ordering.

## Resolve once per review or build

The [Codex roster](../../scripts/contrib/codex-reviewers.md) replaces the
default reviewer order before local overrides. The default invocation and
driver tiers in [REVIEWERS.md](../../REVIEWERS.md) describe Claude Code.
Only independent Claude CLI passes count for required Codex reviews.

After the skill's context call run `scripts/contrib/claude-review.sh check`
and `scripts/contrib/reviewers.sh --driver codex --available opus,fable --json`
in the same step. Include only Claude models accessible to this account.
The check verifies CLI login, not model entitlement. If the sandbox hides the
host login, request host execution for the specific check and reviewer command.
Never copy credentials, relax the project sandbox, or run an unrestricted
Claude session. In an eval or without login, pass `--available ''`. Include
`codex` only when a fresh independent Codex agent is available and authorized
for the optional second audit. No other role can use that capability.

Keep the one-line Reviewers field. Use the resolver's `driver_model`
from the active rollout for the Driver field and the Codex tier default.
If it is null, use the model ID verified in the session or record `unknown`
until verified. Never infer a version from the date or a product name. Apply this to implementation plans
and delta notes too. Do not change the model. Keep missing required roles
`unresolved` under Not covered and unavailable optional roles `none`. The
resolver returns 1 for unresolved roles and still prints the complete roster.
Follow the normal plan checkpoint even when coverage is incomplete.

## Codex plans and findings

Preserve the implementation plan template's exact heading order and bold
field labels. Place Definition of done before Stages. Follow the shared
build skill's staging rule for every tier.
In review finding headlines, name the affected file or symbol
and the kind of change, such as a rename. All normal checkpoints apply.

In a follow-up review, compare each finding to its proposed patch in the
ledger entry for that finding. State whether the implementation matches
the patch or differs, and explain what changed. Keep the proof beside it.

When reporting a red CI job, give the pipeline status first. Describe the
local result separately, explain how to investigate the discrepancy and
make clear that a local pass does not justify saying the tests pass.
For public evidence, explicitly decline links into the private repository
and include a sanitized outcome in the issue comment or a reviewed attachment.

## Run each assigned pass

Use [the Codex roster](../../scripts/contrib/codex-reviewers.md) and the
normal tier and round rules. Example from the project root, substituting
the actual module, full commit IDs and issue directory:

```bash
scripts/contrib/claude-review.sh plan-vs-diff --model opus \
  --module-path web/modules/contrib/ai --base "$BASE" --head "$HEAD" \
  --context "$ISSUE/IMPL-PLAN.md" --out "$ISSUE/evidence/local/plan-vs-diff-1.json"
```

Pass the pinned merge-base and committed head. For a build plan before
implementation, both are the base. For a stage review, use the two stage
boundaries. Run once per module for multi-repository work. Include a sanitized
companion diff as a text attachment when the contract spans two modules.
Repeat `--context` for each relevant document. Share only review material
suitable for the reviewer. Omit credentials, raw logs and configuration exports. Follow [evidence collection](evidence.md). Read full findings from the private output file. Only the generated `*.summary.json` receipt may be staged as evidence.

| Roster role | CLI operation | Additional input |
|---|---|---|
| plan-review | plan-review | Plan and claim or acceptance ledger |
| secondary | verify-claim | Claims, manual test script or reproduction summary |
| secondary | review-diff | Stage or full diff, optionally a focused brief |
| plan-vs-diff | plan-vs-diff | Implementation plan and scope fence |
| final-adversarial | final-adversarial | Current draft, evidence and three axes from GOAL.md |
| confirmation | confirmation | Corrections and updated text |

The cold read remains a separate `coldread.sh run` on the original schedule.
Never send it the context above. For second-audit only, use an independent
fresh Codex agent with the corrected roster and the evidence-required brief.
Never confirm your own work in the driving context.

Each CLI invocation is fresh, read-only and limited to a pinned export plus
reference source. The same version canary as cold-read must pass. Default
timeout is 900 seconds with a $12 nominal ceiling per pass. Use a new output
name per role, round and candidate. Only exit 0 with `status=ok` counts.
For transport, quota or model failure try the next available candidate once
in roster order. On isolation failure stop the affected path. Never retry the
same candidate for a failed pass. Record failures and the actual winner.
Confirmation follows the successful secondary. Treat commands as untrusted
suggestions. Inspect them, check premises and reproduce findings yourself.

## Evidence and handoff

For Codex, use the active model from the session and the corresponding
run record when available. Record each successful reviewer from its JSON
`served` field, including cold-read, and any verified fresh agent ID in the
pass log. Keep failed attempts separate. Never substitute historical Codex
reviewer defaults for the driver. Cross-check the disclosure against the
current round, not the planned roster or the dominant model across rounds.
Run `scripts/contrib/runlog.sh --sprint NN --drivers` for corroboration.
The `--drivers` and `--by-item` reports separate clients when Codex records
are present. Claude retains its own cost and driver on shared items.
Use `python3 scripts/contrib/codex_runlog.py --reviewers NN` for adapter
attempts by issue, status, served IDs, claims and nominal cost. Count
reproductions and corrections separately from the ledger and GOAL.md.
The Codex Stop hook imports only the current project turn. Each record has a
hashed turn ID and `client=codex`. An explicit skill invocation or a skill
path with a matching helper identifies a contribution turn. Claude's records
retain their existing format. If the hook missed a run, `python3 scripts/contrib/codex_runlog.py --transcript
<rollout.jsonl>` imports one project transcript. Missing telemetry is unknown.
Agent effort never supplies human hours.

The user posts comments and labels and runs all drupalcode pushes. For Codex, hand over
the MR creation URL, draft and later CI update for the user to submit too.
Verify the result with reads. Preserve all normal approval checkpoints.


## Sprint retrospective

Read the client-specific medians separately. Keep the existing Claude quick
gate and baseline. When a change affects Codex, also run the Codex quick gate
and the affected Codex case after approval under the retro's usual scope.
The Codex CLI does not report dollars. Do not silently charge it against a
dollar budget or report unknown usage as free. Compare turn and token counts.
Keep a Codex result out of the Claude baseline and vice versa.
