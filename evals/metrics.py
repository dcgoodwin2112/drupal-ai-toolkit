#!/usr/bin/env python3
"""Summarize provider work without printing prompts, traces, paths or recorded text."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import statistics


def measured(values, aggregate=sum):
    """Report sample size so unknown measurements cannot look like zero usage."""
    series = [v for v in values if type(v) in (float, int) and math.isfinite(v) and v >= 0]
    return {"n": len(series), "value": round(aggregate(series), 4) if series else None}


def correct(row):
    """The verdict without the budget. Older results failed a run over a ceiling and kept the breach in `error`."""
    if row["verdict"] == "fail" and "ceiling exceeded" in str(row.get("error") or "") and row.get("graders"):
        return "pass" if all(g["verdict"] == "pass" for g in row["graders"]) else "fail"
    return row["verdict"]


def describe(rows):
    rows = [dict(r, verdict=correct(r)) for r in rows]
    scores = Counter(r["verdict"] for r in rows)
    primary = [r for r in rows if not r.get("reused_from")]
    times = [r.get("duration") for r in primary if r["verdict"] in ("pass", "fail")]
    incomplete_times = [r.get("duration") for r in primary if r["verdict"] not in ("pass", "fail")]
    metrics = {
        "grades": len(rows), "passes": scores["pass"], "failures": scores["fail"],
        "over_budget": sum(bool(r.get("over")) or "ceiling exceeded" in str(r.get("error") or "") for r in rows),
        "errors": scores["error"], "unscorable": scores["unscorable"] + scores["n/a"],
        "incomplete": len(rows) - scores["pass"] - scores["fail"],
        "primary_trials": len(primary), "distinct_primary_cases": len({r["case"] for r in primary}),
        "primary_passes": sum(r["verdict"] == "pass" for r in primary),
        "median_seconds": measured(times, statistics.median),
        "incomplete_median_seconds": measured(incomplete_times, statistics.median),
        "p95_seconds": measured(times, lambda s: sorted(s)[math.ceil(.95 * len(s)) - 1]),
        "cost_usd": measured(r.get("cost") for r in primary),
        "tokens_excluding_cache_reads": measured(r.get("tokens") for r in primary),
        "cache_read_tokens": measured((r.get("usage") or {}).get("cache_read_input_tokens") for r in primary),
    }
    for key in ("tools", "gets", "repeated_gets", "repeated_reads"):
        metrics[key] = measured((r.get("calls") or {}).get(key) for r in primary)
    return metrics


def report(records):
    groups = defaultdict(list)
    for r in records:
        if r.get("regraded_from") or r.get("provider") not in ("claude", "codex"):
            raise ValueError("select original live results only")
        groups[r["provider"], r.get("model") or "unknown", r["arm"]].append(r)
    if not groups:
        raise ValueError("no records")
    return [dict(provider=p, model=m, arm=a, **describe(rows))
            for (p, m, a), rows in sorted(groups.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path, help="original result directories")
    args = parser.parse_args()
    paths = [(d / "results.json").resolve() for d in args.runs]
    if len(set(paths)) != len(paths):
        parser.error("a result directory was selected twice")
    try:
        rows = [r for p in paths for r in json.loads(p.read_text())]
        print(json.dumps(report(rows), indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error("cannot summarize these results: %s" % exc)


if __name__ == "__main__":
    main()
