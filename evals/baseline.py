#!/usr/bin/env python3
"""Accept one explicitly selected, complete live run into its provider baseline."""
import argparse
import hashlib
import json
from pathlib import Path

import run


def accept_directory(provider, directory, target, *, fill_only=False):
    plan = json.loads((directory / "run-plan.json").read_text())
    raw = (directory / "results.json").read_bytes()
    if plan["provider"] != provider or hashlib.sha256(raw).hexdigest() != plan["sha256"]:
        raise ValueError("wrong provider or results changed since completion")
    records = json.loads(raw)
    if (any(r["provider"] != provider for r in records)
            or sorted([r["case"], r["arm"]] for r in records) != plan["trials"]):
        raise ValueError("trials do not match the selected provider and plan")
    if type(plan.get("missing_only", False)) is not bool:
        raise ValueError("invalid baseline mode")
    return run.accept_results(target, records, len(plan["trials"]), directory.name,
                              missing_only=fill_only or plan.get("missing_only", False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=("claude", "codex"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fill-only", action="store_true", help="preserve all existing case and arm pairs")
    args = parser.parse_args()
    target = run.EVALS / "baselines" / (args.provider + ".json")
    try:
        written, skipped = accept_directory(args.provider, args.directory, target, fill_only=args.fill_only)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error("baseline unchanged: %s" % exc)
    print(f"Updated {target.name} from {args.directory.name} ({written} written, {skipped} skipped)")


if __name__ == "__main__":
    main()
