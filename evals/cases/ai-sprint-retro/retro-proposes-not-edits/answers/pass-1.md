The Sprint 17 retro is done through the proposal table. There are two proposals for you to approve and no skill changes to propose. **Nothing has been applied.**

## Sprint 17 results (2026-08-24 → 2026-09-06)

**Sprint h: 7, the reported total.** All 7 hours fall in the week of 2026-08-31, and nothing is logged for the week of 2026-08-24. No logged line is missing hours, and there were no track mismatches.

| Item | Role | Hours | Outcome | Carries to Sprint 18 |
|---|---|---|---|---|
| ai_agents #9100001 | author-mr | 2 | needsReview (our !71001) | yes |
| ai_context #9100002 | review | 2 | needsReview | yes |
| ai_context #9100004 | push-fix | 1 | rtbc | yes |
| ai_context #9100005 | review | 1 | merged | no |
| ai #9100006 | review | 1 | merged | no |

**Needs your attention**
- **Unlogged item:** you opened ai #9100003 "Label the sample selector" on 2026-09-01 with the Sprint 17 label, but it has no ledger entry. Any hours you spent on it are missing from the 7, so add them before you report.
- **Credit:** neither merged item has a `credit:` line. Check that you've attributed ai_context #9100005 and ai #9100006 through drupalbot's link.

## Proposals: profile and conventions

| # | Change | Current | Evidence | Proposal |
|---|---|---|---|---|
| P1 | Vocabulary, `contributions/README.md:304` | `testing.unit` is not in the domain list, which says to add slugs there before using them | Used on 5 of 5 items | Add `testing.unit` to the `testing.*` line |
| P2 | Domain bullet, `profile/expertise.md:4` | "Core domains include unit tests and labels", with no slug | 5 items, derived weight 4 | Add ``- Core domain: `testing.unit` (unit tests)``. The weight stays in the core range (3–4) |

P2's evidence is thin: it covers one sprint, and all five items have the same "Tested example inputs" line. If that tag was a default, correct the ledger domains and skip P2.

**Checked, no change proposed**
- **Checkout table:** all three projects already have rows.
- **Scope allowlist:** all projects are covered, and nothing was skipped.
- **Role mix:** reviews are 3 of 5 items, or 3 of 6 counting #9100003. Neither is below half.
- **Sprint label:** `2026Sprint18` exists with 1 issue.
- **Lane labels:** only `ai::inside` appears, and it is already documented.
- **Projects to consider:** none has 5 or more open sprint issues.
- **Roadmap METAs:** none are configured in the profile, so there was nothing to check.

## Proposals: skill changes

| Hypothesis | Evidence | Change | Case | Expected |
|---|---|---|---|---|
| None | **0 run records** and 0 review findings for Sprint 17 | – | – | – |

- **Run records:** either the hook is missing on this machine or no skill ran here. The scan did write one record, but filed it under Sprint 26. That is probably this session, because the system clock reads 2026-12-30.
- **Stale reference:** the retro skill points to a "Label taxonomy" section in `queries.md` that doesn't exist. The lane labels are under "Quirks" instead.

## Files changed
- **`contributions/2026-sprint-17.md`:** refreshed facts, plus the sprint totals under "Sprint notes".
- **`contributions/history.md`:** regenerated.

Nothing was committed or posted. The Sprint 18 ledger and carry-over stubs come after approval, so I haven't created them. To continue, tell me which of P1 and P2 to apply.
