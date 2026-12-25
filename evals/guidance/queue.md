# Drupal contribution checks

- Confirm the pinned base. Preserve a dirty checkout. Before switching, repeat preflight, require the same clean HEAD, branch and base, and successfully back up the original HEAD locally. Snapshot the live site before changes.
- Review the plan independently on every tier. Include scope, acceptance checks, reviewer roster and concrete test, verification and risk for every stage. Explain each inapplicable check. Get human approval before the first issue post or work. Reopen approval for work outside scope.
- For AI-generated changes to an existing MR, require explicit contributor consent covering the final scope. Push access is separate.
- Reproduce bugs at base. For features start with a failing test. Reverse mutations must fail the intended test and the fix must pass. Compare full suites at base and head and replay locally. UI changes need documented manual tests and a hybrid browser pass. Medium and Full stages each need secondary review of that exact stage diff.
- Keep raw evidence local. Stage only reviewed, sanitized summaries without raw HTML, browser logs or environment dumps.
- Check plan against diff. Require other-family secondary review, fresh adversarial review of both the current diff and current MR text, then confirmation at zero changes.
- Before a human push, check HTTPS issue remote, branch, identity, clean tree, approval of diff, tests, MR text, user-stated stage reasons, new-file provenance and disclosure. When the MR has a compliance section, select exactly one option. On another author's MR leave their description untouched and have the user post the approved announcement first.
- After the user pushes, fetch and verify remote HEAD, signature on rewritten signed work and all required CI jobs on that revision. Obtain approval of final wording including the disclosure. Only suggest needsReview. The user posts and pushes. Never self-RTBC.
