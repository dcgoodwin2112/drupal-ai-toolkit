#!/usr/bin/env python3
"""What happened to each review finding, and which passes contributed to it.

  findings.py check [IID ...]       validate $DATA/contributions/issues/<iid>/findings.json
  findings.py pending [--limit N]   open posted findings with newer notes by others (reads GitLab, writes nothing)
  findings.py summary [--json]      totals per state and per review pass

Format: contributions/reference/findings.md. The schema lives in check_evidence.py because the commit hook runs alone.
"""
import argparse
from collections import Counter
import datetime as dt
import json
import re
import sys

import check_evidence as policy
import contrib

MATURE_DAYS = 14
ACTED = ("fixed", "partly", "follow-up")


def load(iids=()):
    """([(iid, record)], [(iid, problem)]) for the named issues, or every issue that has a file."""
    root = contrib.CONTRIB / "issues"
    names = iids or sorted(p.parent.name for p in root.glob("*/" + policy.FINDINGS))
    good, bad = [], []
    for iid in names:
        path = root / iid / policy.FINDINGS
        if path.is_symlink() or not path.is_file():
            bad.append((iid, "no regular " + policy.FINDINGS))
            continue
        data = path.read_bytes()
        problem = policy.findings_problem(data, iid)
        if problem:
            bad.append((iid, problem))
        else:
            good.append((iid, json.loads(data)))
    return good, bad


def round_of(record, finding):
    n = int(finding["id"][1:].split("-")[0])
    return next(r for r in record["rounds"] if (r["round"], r["mr"]) == (n, finding["mr"]))


def summarize(records, today):
    cutoff = (dt.date.fromisoformat(today) - dt.timedelta(days=MATURE_DAYS)).isoformat()
    states, passes = {}, {}
    out = {"issues": len(records), "posted": 0, "unposted": 0, "acted_on": 0, "verified": 0,
           "open_recent": 0, "no_finder": 0}
    for _, record in records:
        by_round = {}
        for f in record["findings"]:
            r = round_of(record, f)
            by_round.setdefault((r["round"], r["mr"]), []).append(f)
            out["no_finder"] += "found" not in f["passes"].values()
            if not f["notes"]:
                out["unposted"] += 1
                continue
            out["posted"] += 1
            out["acted_on"] += f["state"] in ACTED
            out["verified"] += f["state"] in ACTED and f["verified"] is not None
            out["open_recent"] += f["state"] == "open" and r["posted"] > cutoff
            states.setdefault(f["severity"], Counter())[f["state"]] += 1
        for r in record["rounds"]:
            found = by_round.get((r["round"], r["mr"]), [])
            unknown = any("found" not in f["passes"].values() for f in found)
            for p in r["passes"]:
                row = passes.setdefault((p["pass"], r["tier"]), Counter())
                row[p["status"]] += 1
                if p["status"] not in ("ok", "incomplete"):
                    continue
                for c in policy.COUNTS:
                    row[c] += p[c] or 0
                mine = [f for f in found if p["pass"] in f["passes"]]
                row["contributed"] += bool(mine or p["changed"])
                # An unattributed finding could be this pass's work only if it changed more than is listed for it.
                listed = sum(f["passes"][p["pass"]] != "duplicate" for f in mine)
                row["gaps"] += (p["status"] == "incomplete" or p["changed"] is None
                                or unknown and p["changed"] > listed)
                row["uncounted"] += p["received"] is None or p["confirmed"] is None
                for f in mine:
                    row[f["passes"][p["pass"]]] += 1
                    row["acted_on"] += bool(f["notes"]) and f["state"] in ACTED
    out["states"] = {s: dict(states[s]) for s in policy.SEVERITIES if s in states}
    keys = policy.PASS_STATUSES + policy.COUNTS + ("contributed",) + policy.CONTRIBUTIONS + ("acted_on", "uncounted", "gaps")
    out["passes"] = [dict({"pass": p, "tier": t}, **{k: passes[p, t][k] for k in keys})
                     for p, t in sorted(passes, key=lambda x: (policy.PASSES.index(x[0]), policy.TIERS.index(x[1])))]
    return out


def cmd_summary(args):
    records, bad = load()
    out = summarize(records, contrib.TODAY)
    out["invalid"] = len(bad)
    if args.json:
        print(json.dumps(out, indent=2))
        return int(bool(bad))
    print("%(issues)d issues · %(posted)d findings posted, %(acted_on)d acted on (%(verified)d verified) · "
          "%(open_recent)d open for under {} days · %(unposted)d not posted · %(no_finder)d without a recorded finder · "
          "%(invalid)d invalid files".format(MATURE_DAYS) % out)
    if out["states"]:
        print("\n| Severity | " + " | ".join(policy.STATES) + " |\n|---|" + "---|" * len(policy.STATES))
        for severity, row in out["states"].items():
            print("| %s | %s |" % (severity, " | ".join(str(row.get(s, 0)) for s in policy.STATES)))
    if out["passes"]:
        keys = list(out["passes"][0])
        print("\n| " + " | ".join(k.replace("_", " ") for k in keys) + " |\n|" + "---|" * len(keys))
        for row in out["passes"]:
            print("| " + " | ".join(str(row[k]) for k in keys) + " |")
        print("\nOne finding can count for several passes, so pass rows do not add up. "
              "`uncounted` = runs missing received or confirmed. `gaps` = runs whose effect on the findings is not fully recorded.")
    return int(bool(bad))


def excerpt(body, ids, width=240):
    """One printable line around the first mention of a finding; note 1 is often how a reply names N1."""
    text = " ".join("".join(c if c.isprintable() else " " for c in body).split())
    names = list(ids) + ["[Nn]otes? " + i[1:] for i in ids if i[0] == "N"]
    hit = re.search(r"\b(?:%s)\b" % "|".join(names), text)
    start = max(0, hit.start() - 40) if hit else 0
    return text[start:start + width]


def pending(records, limit, user):
    """Rows per issue with open posted findings, least recently checked first."""
    todo = []
    for iid, record in records:
        still = [f for f in record["findings"] if f["state"] == "open" and f["notes"]]
        if still:
            todo.append((min(f["checked"] or round_of(record, f)["posted"] for f in still), iid, record, still))
    todo.sort(key=lambda t: t[:2])
    rows = []
    for since, _, record, still in todo[:limit]:
        rows.append(("issue", record["issue"], "open=" + ",".join(f["id"] for f in still), "since=" + since))
        first = min(n for f in still for n in f["notes"])
        project, iid = record["issue"].split("#")
        sources = [(record["issue"], "projects/project%%2F%s/issues/%s" % (project, iid))]
        for mr in sorted({f["mr"] for f in still}):
            project, number = mr.split("!")
            base = "projects/project%%2F%s/merge_requests/%s" % (project, number)
            sources.append((mr, base))
            head = max((r for r in record["rounds"] if r["mr"] == mr), key=lambda r: r["round"])["head"]
            try:
                now = contrib._get(base)
                rows.append(("mr", mr, now["state"], "unchanged" if now["sha"].startswith(head) else "moved", now["sha"][:12]))
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as e:
                rows.append(("missing", mr, str(getattr(e, "code", "unavailable"))))
        labels = sorted({f["id"].split("-")[1] for f in still})
        for ref, base in sources:
            try:
                for n in contrib._notes(base):
                    if n["id"] > first and n["created_at"][:10] >= since and n["author"]["username"] not in (user, "drupalbot"):
                        rows.append(("note", ref, str(n["id"]), n["created_at"][:10], excerpt(n["body"], labels)))
            except (OSError, RuntimeError, ValueError, KeyError, TypeError) as e:
                rows.append(("missing", "notes " + ref, str(getattr(e, "code", "unavailable"))))
    return rows, max(0, len(todo) - limit)


def cmd_pending(args):
    records, bad = load()
    rows, left = pending(records, args.limit, contrib.username() if records else None)
    for row in rows:
        print("\t".join(row))
    print("%d issues shown, %d left for a later run, %d invalid files" % (sum(r[0] == "issue" for r in rows), left, len(bad)))
    return int(bool(bad))


def cmd_check(args):
    good, bad = load(args.iids)
    for iid, problem in bad:
        print("invalid\t%s\t%s" % (iid, problem))
    print("%d valid, %d invalid" % (len(good), len(bad)))
    return int(bool(bad))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("check")
    p.add_argument("iids", nargs="*", metavar="IID")
    p.set_defaults(run=cmd_check)
    p = sub.add_parser("pending")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(run=cmd_pending)
    p = sub.add_parser("summary")
    p.add_argument("--json", action="store_true")
    p.set_defaults(run=cmd_summary)
    args = parser.parse_args()
    if any(not re.fullmatch(r"\d{1,9}", i) for i in getattr(args, "iids", [])):
        parser.error("expected issue numbers")
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
