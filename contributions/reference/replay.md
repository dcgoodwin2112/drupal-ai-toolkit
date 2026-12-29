# Replay set

Past merge requests with known findings, used to compare models and efforts before changing who drives or reads a review. The runner is `scripts/contrib/replay.py`. Cases and results are private.

It measures one thing: what a model finds by reading the MR head. It says nothing about executed evidence, the audit passes or the posted text, so a good score alone does not justify a cheaper driver.

## Case

`$DATA/contributions/issues/<iid>/replay.json`:

```json
{"schema": 1, "mr": "example!7", "tier": "small", "title": "MR title as posted",
 "base": "<40-character merge base>", "head": "<40-character reviewed head>",
 "truth": [{"id": "F1", "severity": "should-fix", "files": ["src/A.php"],
            "claim": "Cause and consequence in one or two sentences.", "basis": "reproduced; fixed in 9c1d2e3"}],
 "false": [{"id": "X1", "claim": "A plausible claim that is wrong.", "basis": "the read or command that shows it"}]}
```

- `truth`: findings that were reproduced, or fixed after our review, and can be seen from the code at `head`. Ids `F<n>` or `N<n>`. Leave out findings about issue text, merge conflicts or a later head.
- `false`: claims checked and refuted. Ids `X<n>`.
- No blocker or should-fix in `truth` makes it a clean case.
- Keep every tier, clean cases included. Add an MR only once its findings are settled.

## Run

```bash
python3 scripts/contrib/replay.py check
python3 scripts/contrib/replay.py run --model claude-sonnet-5-6 --effort high --workers 3 --budget-usd 20
python3 scripts/contrib/replay.py score
python3 scripts/contrib/replay.py table --by-tier
```

The reader works like the [cold read](../../scripts/contrib/coldread.py), except that the module under review is left out of the reference code, because a later version can contain the fix. Commits come from git.drupalcode.org into a separate cache. Finished runs are kept, so a repeated command only fills gaps. A run that does not count leaves its log next to the result as `<iid>-<trial>.stream.jsonl`.

## Read the table

| Column | Meaning |
|---|---|
| `major`, `notes` | known findings matched, of those possible |
| `known_false` | candidates that repeat a refuted claim |
| `unchecked_major` | `must` or `should` candidates that match nothing yet |
| `clean_with_unchecked` | clean cases with at least one of those |

An unchecked candidate is not a false alarm. Check it against the code, add it to `truth` or `false`, then score again: a changed case is scored afresh. Do this before comparing precision.

- Opus matches candidates to findings without seeing the model, effort or severity. Read its matches before relying on a difference of one or two findings.
- Most known findings came from Opus and Fable reviews, which favours them.
- One trial per case is noisy. Use three before changing a default.
- The set is for choosing models. Do not tune the brief on it.

## Results

2026-12-29: 12 cases, three trials each, high effort, reading only.

| Model | Should-fix, Small | Medium | Full | Notes | Median nominal cost |
|---|---|---|---|---|---|
| Opus 5.6 | 6/9 | 7/9 | 21/33 | 150/234 | $1.84 |
| Sonnet 5.6 | 6/9 | 5/9 | 21/33 | 128/234 | $0.69 |

The cold read therefore runs on Sonnet for Small tier and on Opus for Medium and Full. The models that drive and audit a review did not change: this test does not cover them.

## Audit input

`audit-input.md`, saved by the review before its text passes ([GOAL.md](../templates/GOAL.md)), keeps the uncorrected findings. With the pass log it can later show which audit model catches the errors. Nothing replays it yet.
