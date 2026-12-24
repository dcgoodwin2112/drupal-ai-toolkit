# Skill and eval changelog

Record shared changes and synthetic eval results here. Keep live evidence private.

## Workflow checks and baseline integrity

- Added six checks for the sprint workflow and nine synthetic behavioral cases. Together with the existing suite this covers all six skills in 45 cases.
- Added controls for missing trials, ignored edits, independent staging, fixture isolation and replay. The baseline importer now expects a matching completion receipt. Use explicit output directories for independent runs.
- Added a templates-only arm, multiple trials, a local extraction benchmark and paired Drupal examples. Model comparisons and private failure records stay local.
- In the December 2026 comparison, both CLIs passed all 17 targeted cases with the skill available. Without the skill, Claude passed 14 and Codex passed 15. These targeted runs leave gaps elsewhere in the per-provider baselines.

## Separate records and synthetic sprint scenarios

- Contribution scripts and skills resolve one records directory. Default workspaces are local and ignored. Personal ledgers, the radar profile, issue files, run records and evidence belong there.
- The sprint scenarios now use fictional activity, notes and ledgers generated offline. Rerun the affected scenarios before comparing live model performance.
