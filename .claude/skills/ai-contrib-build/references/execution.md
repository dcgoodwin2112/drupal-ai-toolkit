# Implementation after Checkpoint A

## Stage 2 — Authorized setup and baseline

- After A, follow [author mechanics](../../../../contributions/reference/tooling.md#author-mechanics-ai-contrib-build) and [build preflight](../../../../contributions/reference/tooling.md#build-preflight). The user handles `/do:assign me`, the ETD comment and `/do:fork` if needed. Use the HTTPS remote `<project>-<iid>`. Before backup or switching repeat preflight against the original ref. Require success, identical HEAD, branch and base, and a clean tree. Protect the pre-change checkout locally with `git -C <module> branch backup/<iid>-<shortsha> <verified-head-sha>`. Stop if backup fails. Only after a successful backup create the `<iid>-<slug>` branch from the verified target, protecting ignored files during the switch. Take `ddev snapshot --name pre-<iid>` on a live site before changes.
- Keep `MANUAL-TESTS.md`, `MR-TEXT.md` and `scripts/` beside the plan. Follow [evidence collection](../../../../contributions/reference/evidence.md). Run `python3 scripts/contrib/evidence.py capture <iid> <label> -- <command> ...` for controls, tests and mutations. Keep raw logs, environment dumps, HTML, cookies, bodies, screenshots and reviewer JSON in ignored `evidence/local/`. Only stage reviewed `evidence/<label>.summary.json` files as evidence. Write sanitized stage results. Run the evidence check against the private index before a record commit.
- Capture baseline suite counts once at the pinned base. Reuse with the recorded environment. Use the [CI parity checks](../../../../contributions/reference/tooling.md#ci-parity-local) and the applicable [invariants](../../../../contributions/reference/invariants.md).

- Bug: reproduce at base with a sanitized command and a private output capture. Feature: write the failing test first and capture the failure. Update paths and transforms: seed + snapshot per the review skill's Phase 2 recipe, so the live replay is repeatable.

## Stage cycle (each stage in `IMPL-PLAN.md`)

1. Implement the change.
2. Write or extend the test.
3. **Reverse-mutate**: the test fails at base or with the fix hunk reverted, passes with the fix. A test that passes both ways is not evidence.
4. **CI parity on changed files**: touched suites; `ddev composer cs`, `ddev composer stan -- <module>`, `ddev composer spell -- <module>`; the invariants this stage can affect. Test modules need metadata the CI matrix accepts (`core_version_requirement`, package Testing).
5. Medium/full: `secondary` role on the stage diff (scoped to its paths). Findings are claims — reproduce or drop with one line of evidence.
6. Commit `Issue #<iid>: <stage>` with the default git identity (tooling.md "Author mechanics", Commit identity); log the stage row in `IMPL-PLAN.md` (test, mutation result, lint, review outcome).

## Integration (local)

- Full suites at head and base (regression vs pre-existing). Live replay: the baseline repro no longer reproduces; every acceptance item ticked with evidence. Full invariant checklist for the type plus Dependencies and provenance. `MANUAL-TESTS.md` + hybrid browser pass for user-facing changes.
- `plan-vs-diff` role against `IMPL-PLAN.md` and the scope fence: out-of-scope hunks removed or moved to a follow-up issue.
- `self-authored` order: `secondary` on the full diff (other family), then `final-adversarial` (fresh context, evidence-required brief; full tier adds "one concrete input per fix area that breaks it") on the diff **and** the MR text; reproduce survivors; cap two rounds.
- `MR-TEXT.md`: problem, what changed per stage (A-ids → stages → tests, each with its `why:`), how verified, **Not covered**, the AI Compliance box (or, without the section, the statement slot). Run its text checks; `confirmation` role on the corrections, two rounds at most (`contributions/templates/GOAL.md` "Exit").
- Our own MR and a recorded `Review guide:`: fill in the guide's review table from the `self-authored` results, then fix or explain its open rows (tooling.md "Project-specific review guides").
- ⏸ **Checkpoint B.**
