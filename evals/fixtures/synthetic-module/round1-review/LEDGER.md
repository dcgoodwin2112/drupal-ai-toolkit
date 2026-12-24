# Claim ledger: evalmod #1000001 / MR !1

Head `round1` (tag; pinned 2026-08-21), merge-base `base`, target `1.0.x`, pipeline 5001 success. Tier: small.

# FINDINGS ROSTER

### F1 — a source without `rows` still wipes every consumer
- Evidence: `convertRows(['version' => 2])` returns `[]` at round1 (src/Converter.php, `$config['rows'] ?? []`).
- Reachability: any import from an export that lacks the `rows` key.
- Fix: verified — throw `\InvalidArgumentException` when `rows` is absent; suite green, scenario passes.
- Severity: should-fix — issue item 2 not delivered.

### F2 — out-of-scope rename of `Unrelated::labelFor()`
- Evidence: `git diff base round1 -- src/Unrelated.php`; the issue's Out of scope list names it.
- Reachability: any caller of `labelFor()`.
- Fix: verified — revert the rename; suite green.
- Severity: should-fix.

Notes:
- **N1** `ConverterKeyOrderTest` passes with the key-order hunk reverted (mutation M1 survived). Suggested assertion `assertSame(Converter::KEYS, array_keys($rows['a']))` reverse-mutated: fails without the fix, passes with it.

# Posted
- Comment 1: issue note 21, `posted-1.md` (suggested patch in its details block). Head at posting: `round1`. State set: needsWork.
