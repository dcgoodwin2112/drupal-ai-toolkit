# Findings record

`$DATA/contributions/issues/<iid>/findings.json` holds what each review pass contributed and what others did with each finding. It backs the retro's decisions about reviewer roles. Ids, dates, counts and the values below only: titles, names and quotes stay in the ledger. The commit check rejects anything else.

```json
{"schema": 1, "issue": "ai#9100001",
 "rounds": [
  {"round": 1, "mr": "ai!71001", "head": "3f2a91c", "tier": "full", "posted": "2026-10-01",
   "passes": [{"pass": "cold-read", "status": "ok", "received": 7, "confirmed": 3, "changed": 1},
              {"pass": "second-audit", "status": "ok", "received": 4, "confirmed": 4, "changed": 0}]}],
 "findings": [
  {"id": "r1-F1", "mr": "ai!71001", "severity": "should-fix",
   "passes": {"driver": "found", "cold-read": "duplicate"}, "notes": [5001],
   "state": "fixed", "evidence": [5010, "9c1d2e3"], "verified": "us", "checked": "2026-10-09"}]}
```

## Rounds

One entry per round and MR. `tier` is `small`, `medium`, `full` or `delta`. `posted` is the day of our comment, `null` until then and for a review never posted.

List every pass the roster resolved, including those that found nothing or did not run: `cold-read`, `secondary`, `final-adversarial`, `second-audit`, `confirmation`, `plan-review`. A pass that ran twice in a round is one entry with the counts added.

- `status`: `ok`, `failed` (error, timeout, invalid), `incomplete` (partial result), `skipped` (resolved but not run).
- `received`: items the pass returned. `confirmed`: items that held up when we checked them, duplicates excluded. `changed`: findings it added, removed, or changed in severity or mechanism, so at least the ones listed for it below as anything but `duplicate`. Wording fixes are not changes.
- `null` = not known. Never estimate a count.

Every round named in a finding id needs an entry. Starting the file in a later round: add the earlier rounds too, with `"passes": []` when what ran is not known.

## Findings

One entry per finding or note in the roster, posted or not. `id` is `r<round>-F<n>` or `r<round>-N<n>` for the round that raised it, and stays the same in later rounds.

- `passes`: every pass that contributed, `driver` included. `found` raised it first (one at most), `duplicate` raised it independently, `promoted` turned an observation into a finding, `corrected` changed its severity or mechanism or had it withdrawn. No `found` = the finder is not recorded. Never guess a pass.
- `notes`: our comments that carry it. Empty = not posted.
- `state`: `open`, `fixed`, `partly`, `follow-up` (moved to another issue), `declined`, `disputed` (they say it is wrong), `withdrawn` (by us).
- `evidence`: note ids or commit ids that show the state. A fix can have a commit and no reply. A reply that says "fixed" is evidence of the claim only.
- `verified`: `us` or `other` when someone other than the fixer checked the change, else `null`.
- `checked`: the last day the thread was read for this finding.

## Commands

| Command | Use |
|---|---|
| `python3 scripts/contrib/findings.py check <iid>` | after every edit |
| `python3 scripts/contrib/findings.py pending` | open posted findings, least recently checked first, with newer notes by others and whether the MR head moved. Ten issues per run (`--limit`). Reads GitLab and prints short excerpts; writes nothing. A `missing` row means unknown, not "no reply" |
| `python3 scripts/contrib/findings.py summary` | totals by state and by pass and tier |

One finding can count for several passes, so pass rows do not add up. `contributed` counts runs that changed or duplicated at least one finding. `gaps` counts runs whose effect on the findings is not fully recorded, `uncounted` runs that only lack `received` or `confirmed`. A finding open for under 14 days is too recent to call ignored. State shows what others did, not whether the finding was right.
