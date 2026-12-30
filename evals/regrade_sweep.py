#!/usr/bin/env python3
"""Regrade every results dir that feeds a provider baseline with the current graders and report verdict flips.

  regrade_sweep.py [provider]        default: claude

A flip on a case whose graders did not change is a grader bug (or a lost artifact) — fix it before trusting new results.
Regrade output dirs carry no artifacts, so a baseline entry that points at one is followed back to the dir it was regraded from.
Exit 1 when any flip is found.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parent
provider = sys.argv[1] if len(sys.argv) > 1 else "claude"
base = json.loads((EVALS / "baselines" / ("%s.json" % provider)).read_text())
want = {(r["case"], r["arm"]): (r["verdict"], r["from"]) for r in base}


def artifact_dir(name):
    """Follow `regraded_from` links until a dir that holds the run's artifacts."""
    seen = set()
    while name not in seen:
        seen.add(name)
        f = EVALS / "results" / name / "results.json"
        if not f.exists():
            return None
        recs = json.loads(f.read_text())
        links = {r.get("regraded_from") for r in recs if r.get("regraded_from")}
        if not links:
            return name
        name = links.pop()
    return None


sys.path.insert(0, str(EVALS))
import sandbox as sb  # noqa: E402

FILE_GRADERS = ("file_exists", "file_unchanged", "git_diff", "table_rows", "count_equal", "section_order", "card_mentions", "card_field", "keyed_set", "command")


def needs_files(case_name):
    """True when any grader of the case reads produced files — such a record is regradable only if the files were captured."""
    hits = sb.find_cases("*/%s" % case_name)
    if not hits:
        return True
    blob = json.dumps(sb.load_case(hits[0])["graders"])
    return '"file:' in blob or any('"type": "%s"' % t in blob for t in FILE_GRADERS)


dirs = {}
for (case, arm), (verdict, src) in want.items():
    d = artifact_dir(src)
    dirs.setdefault(d, []).append((case, arm, verdict, src))

flips, missing, checked = [], [], 0


def regrade(d):
    out = Path(tempfile.mkdtemp(prefix="regrade-sweep-"))
    subprocess.run([sys.executable, str(EVALS / "run.py"), "--regrade", str(EVALS / "results" / d), "--output", str(out)], capture_output=True, text=True)
    return out


with ThreadPoolExecutor(4) as pool:  # each folder regrades in its own sandboxes
    outputs = dict(zip(filter(None, dirs), pool.map(regrade, filter(None, dirs))))
for d, entries in sorted(dirs.items(), key=lambda kv: str(kv[0])):
    if d is None:
        missing.extend(entries); continue
    out = outputs[d]
    got = {(x["case"], x["arm"]): x for x in json.loads((out / "results.json").read_text())} if (out / "results.json").exists() else {}
    for case, arm, verdict, src in entries:
        x = got.get((case, arm))
        stem = EVALS / "results" / d / ("%s-%s" % (case, arm))
        lost = needs_files(case) and not Path(str(stem) + "-files").exists() and not x.get("reused_from") if x else True  # pre-capture run: files never saved
        if x is None or lost:
            missing.append((case, arm, verdict, src)); continue
        checked += 1
        if x["verdict"] != verdict:
            fails = [g["name"] for g in x.get("graders", []) if g.get("verdict") != "pass"]
            flips.append((case, arm, verdict, x["verdict"], d, fails, x.get("error")))
for case, arm, verdict, src in missing:
    print("MISSING  %-32s %-7s baseline=%s from=%s (no artifacts to regrade)" % (case, arm, verdict, src))
for case, arm, was, now, d, fails, err in flips:
    print("FLIP     %-32s %-7s %s → %s  in %s  graders=%s %s" % (case, arm, was, now, d, ",".join(fails) or "-", err or ""))
print("sweep: %d record(s) regraded, %d flip(s), %d missing" % (checked, len(flips), len(missing)))
sys.exit(1 if flips else 0)
