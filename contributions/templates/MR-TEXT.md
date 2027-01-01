# MR text: <project> #<iid> / MR !<mr>

Two texts: the **MR description** (what a reviewer of the diff needs) and the **issue comment** (what the queue needs). Same facts, no contradictions between them. Both go through the checks below and the `confirmation` role before Checkpoint C.

## MR description

**Problem** — <one paragraph; link the issue; for fix rounds, the review comment it answers>.

**What changed** — one bullet per stage, in A-id order:
- A1 → Stage 1: <change> (`<file>`), test `<name>` — why: <one clause the author can defend in review>.
- …
- Design note: <deviation from the issue's stated approach and why> (omit if none).

**How it was verified**
- Tests: <suites at head, counts>; each new test reverse-mutated (fails at base / with the hunk reverted).
- Live: <baseline repro → no longer reproduces; the commands and outputs in a `<details>` block below or an attachment — never a link into this repository>.
- Static: phpcs, phpstan (module config), cspell on changed files.
- CI: pending at MR creation (no url, no success claim — the pipeline runs after the push); replaced with `pipeline <url> <result> across <matrix>` once it finishes (no renewed approval; the Checkpoint C statement may then cite it).

**Not covered** — <what was not tested and why; what a reviewer should still check>.

Reviewed by: <ids from the Reviewers line that actually ran, comma-separated>

AI Compliance: tick exactly one box in the template's section (`contributions/reference/tooling.md` "AI Compliance" — AI Generated Code for skill-written code) and add no statement. Fix round on someone's MR: there is no MR description of ours; the author's box stays theirs, and our disclosure is the announcement and post-push comment statements. Project without the section: the last line is the statement drafted at Checkpoint B (the MR is opened right after B, before C) from the fact checklist (tooling.md "Statement") and edited by the user before they post it.

## Issue comment

<3–8 lines: what was pushed (commits), which acceptance items / review findings it addresses, the CI link, what the maintainer needs to decide (design note), ending with the drafted statement in its details block, which the user edits before posting; then `/do:label ~"state::needsReview"` as a separate note. Both posted by hand (tooling.md "Posting")>.

## Text checks (run each; log the pass)

- **Traceability**: every A-id appears in "What changed"; every stage names its test; nothing in the diff lacks an A-id (else it is out of scope).
- **Exact claims**: every verification sentence matches a recorded command/output or CI job; counts re-read from output, not memory; no "all"/"always" from one case.
- **Consistency**: MR description and issue comment agree on commits, findings addressed, and what remains.
- **Plain language**: readable in under 3 minutes; one idea per sentence; no unexplained shorthand.
- **Concise**: MR description ≤ 400 words outside `<details>` blocks; longer material moves into a details block or an attachment, never a link into this repository.
- **Provenance**: the Dependencies and provenance lines (`contributions/reference/invariants.md`) ticked in IMPL-PLAN Integration; new files free of foreign license headers.
- Confirmation role: <model> — <n> changes → 0.

## Posted
- MR description set <date>; issue comment note <id> (`posted-<n>.md`); head at posting `<sha>`.
