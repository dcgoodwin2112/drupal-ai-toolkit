# Manual browser test script — <project> MR !<mr> (#<iid>)

Browser-first pass for the `needs manual testing` tag. Prepared state: <sync dirs / fixtures, visible in DDEV as `/var/www/html/...`>. Snapshots: `<base>-seeded` (pre), `post-<step>` (after).

For a changed control, repeat with keyboard only. Record its accessible name, focus before and after rebuild, status announcement and the value that is finally saved. Keep raw browser evidence local.

Parts run in order; each continues the previous state. Re-enter the <after> state at any time:

```bash
ddev snapshot restore post-<step> && ddev drush cr && ddev drush uli --uid=1
```

**Every restore logs you out** — use the printed `uli` link before visiting admin pages. Module checkout must be on `<branch>`.

---

## Part A — <first user-visible flow>

State setup:

```bash
ddev snapshot restore <base>-seeded && ddev drush cr && ddev drush uli --uid=1
```

- [ ] **A1.** Visit `<path>` → <action>. **Expect:** <observable result>.
- [ ] **A2.** …

## Part B — <verify in the admin UI>

- [ ] **B1.** `<path>`. **Expect:** …

## Part C — <authoritative terminal check for data the UI hides>

```bash
ddev drush ev '<php>'
```

**Expect:** …

## Part D — <optional: reproduce finding Fn (destructive; self-contained)>

Cleanup:

```bash
ddev snapshot restore post-<step> && ddev drush cr && ddev drush uli --uid=1
```

---

## Coverage map (vs. the issue's fix areas)

| Fix area | Steps |
|---|---|
| 1. <area> | A1–A2 |

Not browser-coverable (kernel/unit tests + CLI review instead): <list>.
