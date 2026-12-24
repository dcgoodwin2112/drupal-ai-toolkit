# Reviewer defaults when Codex drives

These rows replace the standard candidates only in Codex sessions. The briefs
and phase boundaries in REVIEWERS.md still apply. Each pass starts fresh.

| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| secondary | Claim verification or independent diff review | 1. Opus via CLI · 2. Fable via CLI | Reproduce or drop |
| confirmation | Corrections | = secondary | Counter-evidence only |
| plan-review | Before implementation or a qualifying review | 1. Opus via CLI · 2. Fable via CLI | Sequencing and coverage |
| plan-vs-diff | After implementation | 1. Opus via CLI · 2. Fable via CLI | Identify missing work and out-of-scope changes |
| final-adversarial | Fresh read of findings or MR text | 1. Fable via CLI · 2. Opus via CLI | Three axes |
| second-audit | optional, Full tier or requested, distinct from final-adversarial | 1. fresh Codex agent | Corrected roster only |
