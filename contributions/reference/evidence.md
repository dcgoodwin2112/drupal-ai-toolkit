# Evidence for reviews and builds

Resolve `DATA` per [record storage](../README.md#record-storage). Keep private captures under `$DATA/contributions/issues/<iid>/evidence/local/`. Only reviewed, generated `evidence/<label>.summary.json` files belong in Git as evidence. Use short labels such as `base-unit-1`, `head-unit-1`, or `mutation-2`. Never put names, credentials, URLs or request data in labels.

## Collect

From the outer repository root, replace the sample issue ID and test path. The wrapper runs the command once without a shell. Both streams go to an owner-only log. It returns the command's exit status, including an expected failure in a control or mutation run.

```bash
iid=1000001
python3 scripts/contrib/evidence.py capture "$iid" base-unit-1 -- ddev composer test -- web/modules/contrib/example/tests/src/Unit
```

Use a new label for every run. The summary records UTC time, exit code and recognized numeric totals from a single PHPUnit result or HTTP replay. It contains no arguments or output text. Check the local log for missing or ambiguous totals, skipped tests and false successes. A shell exit code alone does not establish a passing test or green CI.

For browser captures and other tools that write files themselves, create the private directory first and direct their output there. The wrapper cannot redirect files a program writes independently.

```bash
private=$(python3 scripts/contrib/evidence.py local "$iid")
```

Avoid collecting environment dumps. If needed, keep them in that private directory along with raw logs, configuration exports, HTML, request and response bodies, HAR files, cookies, screenshots, traces, diffs and reviewer output. Never send these files to a reviewer or paste them into a ledger, draft, issue, fixture or chat. Supply synthetic inputs and use secret storage for any required credentials. Inspect legacy scripts for old output paths, hardcoded secrets and unsafe redirects before reuse. Do not overwrite previously tracked evidence.

## Review and summarize

The review runners store private JSON and optional streams in `evidence/local/`. They also write a sibling summary directly under `evidence/` with the date, reviewed revisions, role, status, recognized served model IDs, claim count and nominal cost. Read candidates only from the private file after the independent verdicts. Failed attempts never count toward reviewer credit. Migrated receipts keep these fields. See the historical evidence index below for the original data.

For each claim, record the short label, pinned revision, sanitized reproduction steps, expected and observed behavior, relevant counts, coverage gaps and verdict in the ledger or stage results. Compare base, head, mutations and CI separately. Keep sensitive arguments, personal data, absolute home paths and diagnostic excerpts out of summaries and working docs. A second machine can repeat the scenario from this description. If a public comment needs an illustration, recreate it with fictional data and have the user review the sanitized copy before handoff.

## Historical evidence index

Open `evidence/legacy.summary.json` in an issue folder. Its `records` list identifies the plans, claim ledgers, review rounds, manual results and posted texts available at migration. Those documents remain the source for verdicts, coverage gaps, reproduced claims and corrections. For reviewer role, model, revision, candidate count, cost and status, use the individual `*.summary.json` receipts. Count a receipt once. Its entry in the index is only an inventory record.

Each capture has a short lookup label and byte count. The index lists recognizable PHPUnit results, exit codes, HTTP statuses and pipeline states in source order. A single capture can contain multiple overlapping or repeated runs. Do not add them together. `reported_counts` are numbers mentioned in prose. Mutation markers count lines containing the words “killed” or “survived” in mutation captures. Confirm individual verdicts against the ledger. A byte count alone means that no supported result was extracted.

For older citations such as `evidence/round2/suites.txt`, look in `evidence/local/legacy/round2/suites.txt` on the original machine. The corresponding index label is `round2-suites-txt`. Lowercase the relative name and replace runs of punctuation other than hyphens and underscores with a hyphen. Older `contributions/reviews/` paths now start at `contributions/issues/`. Keep historical scripts as records. Before rerunning one, adapt inputs to the archived paths and direct fresh output to a new local label. Do not edit the archive.

Run `python3 scripts/contrib/legacy_evidence.py` on the machine holding the originals. It checks private SHA-256 manifests, regenerates observations in memory and reconciles historical reviewer receipts. A new clone has the indexes and receipts only. Back up the ignored `evidence/local/` directories and their `legacy-sha256.json` manifests privately before changing machines or cleaning ignored files. The label `legacy` is reserved.

## Check before commit

Stage specific reviewed paths only in the separate private repository. Inspect its staged diff locally. Check its index from the toolkit as follows.

```bash
TOOLKIT=$PWD
DATA=$(python3 scripts/contrib/data_dir.py) && test -d "$DATA/.git" && (
  cd "$DATA" && python3 "$TOOLKIT/scripts/contrib/check_evidence.py"
)
```

With an unversioned workspace, keep everything local. In the toolkit, `python3 scripts/contrib/check_evidence.py` checks the toolkit index and rejects private record paths, including force-added summaries. The check reads the Git index, rejects raw evidence and validates the exact summary and [`findings.json`](findings.md) schemas, even for force-added files. It allows removal of old captures and leaves unchanged history alone. It also blocks common capture extensions elsewhere in issue folders. It does not analyze the meaning of prose in working documents. Use the [privacy audit](../../scripts/privacy/README.md) for a broader scan.

Install the same check once per toolkit and private checkout with `python3 scripts/contrib/check_evidence.py --install`. It installs a standalone pre-commit hook in an empty default slot. It upgrades an exact copy of the earlier project hook and never replaces a custom hook. When a hook already exists, run the checker from it and propagate failures. Recheck installed copies after policy changes. CI checks each new commit in the range, including evidence deleted later. Module clones have their own indexes.
