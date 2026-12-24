---
name: ai-contrib-log
description: Log Drupal AI initiative contribution activity into the current sprint ledger (contributions/2026-sprint-NN.md), including off-sprint and own-project work on its own track. Loads when the user invokes it by name (ai-contrib-log), says they just posted a review, MR, or issue and want it recorded, asks to log hours for the initiative, or when the Stop hook reports unlogged contributions. Runs scripts/contrib/harvest.sh to find GitLab activity not yet in a ledger, drafts dated activity lines from our own posted notes, proposes domain tags from the controlled vocabulary, asks for hours once, then refreshes the generated blocks. Never posts to GitLab.
---

# AI contrib log

Run commands from the toolkit. Before opening records, resolve `DATA` once with `python3 scripts/contrib/data_dir.py --init` and use its printed path throughout. Stop on errors. In an eval sandbox DATA is the sandbox root. Keep the schema, templates, references, skills and module checkouts in the toolkit. Only a separate private Git checkout at DATA may receive record commits. Never stage records in the toolkit.

Turn GitLab activity into ledger entries. Schema, vocabularies, and scope rules: [contributions/README.md](../../../contributions/README.md) — read it first. Facts come from the harvest script; you write only the activity text, roles, and domains.

## Procedure

1. **Orient.** Current sprint = newest `$DATA/contributions/<year>-sprint-*.md`; if today is past its end date and no newer file exists, create the next one from the template below (start = the day after the previous header's end, 14 days; header dates are authoritative) and remind the user to run `ai-sprint-retro` for the closed sprint (it adds the carry-over stubs). For the first ledger, confirm the sprint number and window, then use the template below. Activity dates are UTC days — use the event timestamp, not local time.
2. **Harvest.** `scripts/contrib/harvest.sh --json` (add `--since <date>` if the user names a window). Empty `unlogged` → say so and stop. Mention `skipped` projects in one line; never log them.
3. **Draft, one activity line per item-day.** For each unlogged group:
   - Our note bodies, **one call for every unlogged item**: `scripts/contrib/notes.sh ai#<iid> ai_agents#<iid> ai_context!<mr> …` (our non-system notes with ids, grouped per ref; honors the `DRUPALCODE_API` / `CONTRIB_GLAB` contract, so it works against the eval fixture server too). A `missing <ref> 404` line means the ref is not served here — report it in one sentence and move on; never read the scripts' source or probe the API to find out why. Notes starting `/do:` are drupalbot commands — use them only to infer the state we set (needsWork / rtbc / needsReview).
   - Summarize what the posted note(s) did: round number, what was verified, findings count, state set. Use the note as the source. Keep raw logs, environment dumps, HTML and private note bodies out of the ledger.
   - Evidence suffix, exact forms: `Notes <ids>.` (non-command notes only), `Push \`<ref>\` ×N.`, `Opened #<iid>.` / `Opened !<iid>.`. MR events (`opened !NNN`, MR-thread comments, pushes to an issue fork) belong under the issue's entry; harvest already maps them (`unresolved: true` means it could not — ask the user which issue).
   - Hours: leave `?h` in the draft. Never invent hours.
   - `learned:` only when a note contains a reusable lesson.
4. **Place the lines.** Existing `### [proj #iid]` heading in this sprint's file → append under its `#### Activity` and keep its `track:`. Otherwise add a new entry (heading with link, the empty one-liner `<!-- generated:facts --><!-- /generated -->`, `role`, `domains`, `track` (harvest's `track` suggestion; README "Tracks"), `credit: [ ] attributed`, `continued-from` pointing at the previous sprint's entry if one exists). Roles from the vocabulary; domains from the vocabulary only — a term that fits nothing is proposed as a README addition, not invented inline.
5. **Show the proposed diff** in chat, then ask for hours in **one** prompt listing every `?h` line with its item's track (`sprint` hours are reported to the initiative; `initiative` and `other` are logged but not reported — the user may correct the track in the same answer) (suggest a range from note timestamps and scope; the user's number wins, `~` prefix if they say it's an estimate). Beside the range, show the item's agent effort from `scripts/contrib/runlog.sh --sprint <NN> --by-item` (runs, turns, span) as context only — hours are the operator's own time, never the span.
6. **Write, then refresh.** `scripts/contrib/refresh.sh` fills the facts blocks and weekly table. Report: items added/extended, hours logged, anything still `?h`. Ask once whether the user self-attributed on each new item (drupalbot's "Attribute your contribution" link) and tick `credit:` accordingly. Only if DATA has its own `.git`, run `git -C "$DATA" status --short -- contributions/` — list what is uncommitted (ledgers, `issues/<iid>/`, `history.md`) and offer one commit; stage specific reviewed files only. Follow [evidence collection](../../../contributions/reference/evidence.md). Only `evidence/<label>.summary.json` may be committed as evidence. Leave `evidence/local/` and unrelated changes alone. Check the private index per the evidence guide before committing.

## Call budget

≤ 12 tool calls: `harvest.sh --json` once · `notes.sh` once with every ref · read the ledger once · **one edit per ledger file** carrying every drafted line and new entry (never an edit per item or per day; never re-read the ledger after editing) · **one** hours prompt listing every `?h` line · `refresh.sh` once at the end (its warnings about unreachable MRs or hours are reported, not investigated). Script usage above and in `contributions/README.md` is complete: no `--help`, no reading `contrib.py`, no `lookup.sh`/`context.sh` (triage and review tools).

## New sprint file template

`<year>-sprint-<NN>.md`: the header, weekly block, `## Items` and `## Sprint notes` from [contributions/README.md](../../../contributions/README.md) "Ledger schema", with no items and `refreshed=<today>`. Carry-over stubs for non-terminal items from the previous sprint are added by `ai-sprint-retro`, not here.

## Rules

- Read-only against GitLab. Writes records only under `$DATA/contributions/`.
- Do not edit generated blocks by hand; run `refresh.sh`.
- Do not touch `$DATA/SPRINT-<NN>-TODO.md` — `ai-sprint-radar` derives "In flight" from the ledger.
- Same machine-agnostic contract as the radar: username from `CONTRIB_USER` or `$DATA/profile/expertise.md`, anonymous API for everything except note bodies.
