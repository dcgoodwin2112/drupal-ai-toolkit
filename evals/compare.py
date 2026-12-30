#!/usr/bin/env python3
"""Run the same cases against two versions of the guidance and compare the answers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
# What a sandbox copies from the toolkit. Everything else comes from the current evals.
GUIDANCE = (".claude/skills", "scripts/contrib", "contributions/reference", "contributions/templates",
            "contributions/README.md", "REVIEWERS.md")
WORKTREE = "worktree"


def git(*args, root=ROOT):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout


def worktree_files(paths, root=ROOT):
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *paths, root=root)
    return sorted({os.fsdecode(p) for p in listed.split(b"\0") if p and (root / os.fsdecode(p)).is_file()})


def export(ref, dest, root=ROOT):
    """Guidance from `ref`, everything else from the working tree, so only the guidance differs."""
    for rel in worktree_files(["."], root):
        if ref == WORKTREE or not any(rel == g or rel.startswith(g + "/") for g in GUIDANCE):
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, dest / rel, follow_symlinks=False)
    if ref != WORKTREE:
        present = [g for g in GUIDANCE if git("ls-tree", "--name-only", ref, "--", g, root=root).strip()]
        archive = git("archive", ref, "--", *present, root=root)
        subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)


def differences(old, new):
    """Guidance files that differ, and any other file that differs, which would spoil the comparison."""
    def files(top):
        return {str(p.relative_to(top)): p.read_bytes() for p in top.rglob("*") if p.is_file() and not p.is_symlink()}
    a, b = files(old), files(new)
    changed = sorted(p for p in a.keys() | b.keys() if a.get(p) != b.get(p))
    inside = [p for p in changed if any(p == g or p.startswith(g + "/") for g in GUIDANCE)]
    return inside, [p for p in changed if p not in inside]


def fisher(a, n, b, m):
    """Two-sided Fisher exact test for a of n passes against b of m."""
    if not n or not m:
        return 1.0
    total, hits = n + m, a + b
    def p(k):
        return math.comb(n, k) * math.comb(m, hits - k) / math.comb(total, hits)
    observed = p(a)
    return min(1.0, sum(p(k) for k in range(max(0, hits - m), min(n, hits) + 1) if p(k) <= observed * (1 + 1e-9)))


def tally(rows):
    """Errors and contaminated sandboxes are not answers, so they never count as failures."""
    out = {}
    for r in rows:
        t = out.setdefault(r["case"], dict(passed=0, graded=0, incomplete=0, over=0, tools=[]))
        if r["verdict"] in ("pass", "fail"):
            t["graded"] += 1
            t["passed"] += r["verdict"] == "pass"
            t["over"] += bool(r.get("over"))
            if not r.get("reused_from") and (r.get("calls") or {}).get("tools") is not None:
                t["tools"].append(r["calls"]["tools"])
        else:
            t["incomplete"] += 1
    return out


def verdict(old, new):
    if old["incomplete"] or new["incomplete"]:
        return "incomplete"
    p = fisher(old["passed"], old["graded"], new["passed"], new["graded"])
    if p >= .05:
        return "no clear difference (p=%.2f)" % p
    return "%s (p=%.3f)" % ("better" if new["passed"] / new["graded"] > old["passed"] / old["graded"] else "worse", p)


def table(old, new):
    lines = ["| case | old | new | result | over budget old / new | median tool calls old / new |", "|---|---:|---:|---|---|---|"]
    empty = dict(passed=0, graded=0, incomplete=1, over=0, tools=[])
    for case in sorted(old.keys() | new.keys()):
        a, b = old.get(case, empty), new.get(case, empty)
        mid = lambda t: "%g" % statistics.median(t["tools"]) if t["tools"] else "—"  # noqa: E731
        lines.append("| %s | %d/%d | %d/%d | %s | %d / %d | %s / %s |" % (
            case, a["passed"], a["graded"], b["passed"], b["graded"], verdict(a, b), a["over"], b["over"], mid(a), mid(b)))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("old", help="Git revision with the old guidance")
    ap.add_argument("new", nargs="?", default=WORKTREE, help="Git revision, or `worktree` (default) for uncommitted guidance")
    ap.add_argument("--cases", required=True, action="append", help="<skill>/<case> glob, repeatable")
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--budget-usd", type=float, required=True, help="limit for the whole comparison, split evenly over cases and versions")
    ap.add_argument("--jobs", type=int, default=4, help="cases run at the same time")
    ap.add_argument("--claude-model")
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = (a.output or ROOT / "evals/results" / ("compare-" + stamp)).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        ap.error("use an empty output directory")
    names = sorted({"/".join(d.parts[-2:]) for g in a.cases for d in (ROOT / "evals/cases").glob(g) if (d / "prompt.md").exists()})
    if not names:
        ap.error("no cases matched")
    with tempfile.TemporaryDirectory(prefix="eval-compare-") as tmp:
        trees = {side: Path(tmp) / side for side in ("old", "new")}
        for side, ref in (("old", a.old), ("new", a.new)):
            trees[side].mkdir()
            export(ref, trees[side])
        inside, outside = differences(trees["old"], trees["new"])
        if outside:
            ap.error("files outside the guidance differ: %s" % ", ".join(outside[:5]))
        if not inside:
            ap.error("the guidance is the same in both versions")
        print("changed guidance: %s" % ", ".join(inside), flush=True)
        # Both sides of a case start together, so neither gets a different time of day.
        jobs = [(side, name) for name in names for side in ("old", "new")]
        share = a.budget_usd / len(jobs)

        def run(job):
            side, name = job
            target = out / side / name.replace("/", "__")
            cmd = [sys.executable, "evals/run.py", "--cases", name, "--provider", "claude", "--arms", "with", "--repeat", str(a.repeat),
                   "--budget-usd", "%.4f" % share, "--keep-going", "--output", str(target)]
            if a.claude_model:
                cmd += ["--claude-model", a.claude_model]
            done = subprocess.run(cmd, cwd=trees[side], capture_output=True, text=True)
            found = target / "results.json"
            rows = json.loads(found.read_text()) if found.exists() else []
            if len({r.get("trial", 1) for r in rows if r["case"] == name.split("/")[1]}) < a.repeat:
                rows.append(dict(case=name.split("/")[1], verdict="error"))
                lines = (done.stderr.strip() or done.stdout.strip()).splitlines() or ["no output"]
                why = next((l for l in lines if l.startswith("budget reached")), lines[-1])
                print("incomplete: %s %s: %s" % (side, name, why), flush=True)
            return side, rows

        rows = {"old": [], "new": []}
        with ThreadPoolExecutor(a.jobs) as pool:
            for side, got in pool.map(run, jobs):
                rows[side] += got
    old, new = tally(rows["old"]), tally(rows["new"])
    cost = sum(float(r.get("cost") or 0) for side in rows.values() for r in side)
    text = "# %s against %s\n\nChanged guidance: %s\n\n%s\n\nCost $%.2f. Read the answers under %s before trusting a count.\n" % (
        a.new, a.old, ", ".join(inside), table(old, new), cost, out.name)
    (out / "compare.md").write_text(text)
    print(text)
    print("results: %s" % out)
    sys.exit(1 if any(t["incomplete"] for t in [*old.values(), *new.values()]) else 0)


if __name__ == "__main__":
    main()
