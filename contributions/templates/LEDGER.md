# Claim ledger: <project> #<iid> / MR !<mr>

Head `<sha>` (pinned <date>), merge-base `<sha>`, target `<branch>`, pipeline `<status/url>`. Tier: <small|medium|full>.
Each claim: verify method → phase. Status filled in as phases complete.

## A. <fix area 1>
- **C1** <claim>. [<method>; phase]
- **C2** …

## B. <fix area 2>
- **C…**

## Out-of-scope guard
- **C…** No <thing the issue excludes>. [Phase 1]

## Observations from the diff read (to pursue)
- **O1** <what might break, why> → scenario <n>; candidate finding / note only.

## Invariants (contributions/reference/invariants.md, MR type: <type>)
- <invariant> → ✓/✗ <evidence>

## Mutation targets (Phase 4)
- **M1** revert <hunk> → expect <test> to fail.

---

# Phase 1 findings (@ <sha>, <date>)
## Per-claim verdicts
- C1 ✓/✗ — <evidence>
## New/updated observations

# Cold read (<date>)
<served model id> at `<sha>`: <received> / <duplicates> / <premise wrong> / <reproduced> / <in report>. (Or: not run — <status>.)
- C<n> → <duplicate of C…/O… | dropped: <the read or command that shows the premise wrong> | O<n>: <scenario or test>>

# Phase 2 results (<date>)
## Control run @ merge-base — <bugs reproduced?>
## MR run — claim verdicts
## Invariant results

# Phase 3 results (<date>)
- 3a ✓/✗ — <summary label, expected vs observed behavior and counts>

# Phase 4 results (<date>)
## Suite runs (head vs merge-base vs CI)
## Mutation checks (tree clean before/after each)
- M1: <killed / SURVIVED → finding>

# Phase 5 results (<date>)
Round 1 (<model>, repro required): <claims received> / <with repro> / <reproduced by us> / <dropped>. Premise checks: <…>.
Round 2 (only if round 1 produced a reproduced should-fix): …

# FINDINGS ROSTER (triaged at the Phase 5 ⏸, posted at Checkpoint C)

One card per finding; a card without the first four lines does not enter the roster.

### F1 — <headline>
- Evidence: <reproduced live: sanitized command → observed result | test totals | tag/source-verified | read at file:line>
- Reachability: <how a real site gets here>
- Fix: <verified — suite green, scenario passes | direction only, untested>
- Severity: <blocker | should-fix | note> — <why the maintainer acts before the next tag>
- Passes: <driver | cold-read | secondary | …>: <found | duplicate | promoted | corrected> (reference/findings.md)

Table rows (review guide only): <row → F-id/N-id, per posted table>

Notes (N1…): <pre-existing / out-of-scope / release-note material>

# Not covered
- <what was not tested and why>

# Corrections (<date>)
- <anything found wrong before/after posting, and what was done>

# Posted
- Comment 1: note <id>, `posted-1.md`; Comment 2: note <id>, `posted-2.md`. Head at posting: `<sha>`.
