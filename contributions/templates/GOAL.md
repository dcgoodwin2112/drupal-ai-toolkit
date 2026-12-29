# Goal: publication-ready review of <project> MR !<mr>

Text convergence = three fixed passes on the findings roster, each on one axis, by the `final-adversarial` role; on a Full-tier review (or on request) the `second-audit` role on the corrected text; then the draft with its statement and `scripts/contrib/draft_check.py` on it, then the `confirmation` role on the corrections (roles: `REVIEWERS.md`). Exit below. Log every pass below.

Before pass (a), save the exact text given to `final-adversarial` as `audit-input.md` in the issue folder and never edit it: it is the uncorrected version for the [replay set](../reference/replay.md).

## Pass (a) — mechanism and evidence
- Every explanatory sentence cites a file:line read in this session, a command output, or a tag. Unsupported sentence → verified now or cut.
- Each finding's repro steps re-executed exactly as written, from a clean snapshot.
- Numbers (test counts, line numbers, tags) re-checked against captured evidence, not memory.
- The statement names only roster ids confirmed from session logs (tooling.md "Statement").

## Pass (b) — reachability and strength
- Each headline is exactly as strong as its evidence (no "silently" without proof of silence; no "always" from one case).
- Each finding states how a real site reaches the state (deploy order, partial landing, migration origin, user action).
- Pre-existing behavior and out-of-scope observations → follow-up issues (offered), not the comment.
- Nothing re-litigates a recorded decision without new evidence.

## Pass (c) — fix validity
- Each suggested fix was applied and tested ("verified — suite green, scenario passes") or is labeled "direction only, untested".
- A fix must not break the ordinary path (imports, saves) it sits next to; say what was checked.

## Language (checked in every pass)
- Readable in under 5 minutes. Impact → repro → fix. One idea per sentence; no unexplained shorthand. Notes: max 3, max 2 sentences each, each naming an action the maintainer can take (else ledger only). A **Not covered** section lists what was not tested.
- Length limits and evidence placement: tooling.md "Statement".

## Exit
Confirmation (second model, corrections only) runs at most two rounds. Round 2 only when round 1 changed something, on those changes alone.
- Zero changes, or only wording left after round 2: apply it and stop.
- Round 2 still changes a mechanism, a reachability claim, a fix or a severity: run the command that decides it. Still unsettled → cut the claim, or label the fix "direction only, untested", and name it at Checkpoint C.

Also required: every finding reproduced-as-written; user approval to post; MR head re-fetched and unchanged (or delta-checked).

## Pass log
- (a) <date>: <corrections>
- (b) <date>: <corrections>
- (c) <date>: <corrections>
- second-audit <date>: <model> — <n> corrections, <m> changed a finding (Full tier or on request; otherwise "not run")
- draft check <date>: <n> wrong, <n> by hand, all settled
- confirm <date>, round <1|2>: <model> — <n> changes, <m> to a mechanism, reachability, fix or severity
