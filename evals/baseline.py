#!/usr/bin/env python3
"""Merge run results into a provider baseline: the newest verdict per (case, arm) wins.

  baseline.py <provider> [results/<ts> ...]   default: every results dir, oldest → newest
"""
import json
import sys
from pathlib import Path

EVALS = Path(__file__).resolve().parent
provider = sys.argv[1] if len(sys.argv) > 1 else "claude"
dirs = [Path(d) for d in sys.argv[2:]] or sorted(EVALS.glob("results/*/"))
base = EVALS / "baselines" / ("%s.json" % provider)
merged = {(r["case"], r["arm"]): r for r in (json.loads(base.read_text()) if base.exists() else [])}
for d in dirs:
    f = d / "results.json"
    if not f.exists():
        continue
    for r in json.loads(f.read_text()):
        prov = r.get("provider", "")
        if prov.startswith("reuse:"):  # records from before provider attribution: trust them only when their dir is named explicitly
            if len(sys.argv) <= 2:
                continue
        elif prov != provider:
            continue
        if r["verdict"] in ("error", "contaminated"):
            continue
        merged[(r["case"], r["arm"])] = {"case": r["case"], "arm": r["arm"], "verdict": r["verdict"], "turns": r.get("turns"), "cost": None if provider == "codex" and r.get("cost") is None else round(r.get("cost") or 0, 2), "model": r.get("model"), "from": d.name}
base.parent.mkdir(exist_ok=True)
base.write_text(json.dumps(sorted(merged.values(), key=lambda x: (x["case"], x["arm"])), indent=1) + "\n")
for r in sorted(merged.values(), key=lambda x: (x["case"], x["arm"])):
    cost = "—" if r.get("cost") is None else "$%s" % r["cost"]
    print("%-32s %-8s %-10s turns=%-4s %s" % (r["case"], r["arm"], r["verdict"], r.get("turns"), cost))
