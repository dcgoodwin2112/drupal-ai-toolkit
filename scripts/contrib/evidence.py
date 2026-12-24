#!/usr/bin/env python3
"""Capture private output and generate fixed-field evidence for the issue ledger."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import check_evidence as policy

import data_dir

ROOT = data_dir.resolve()


def local(iid):
    if not re.fullmatch("[0-9]+", iid):
        raise ValueError("expected numeric issue ID")
    folder = ROOT / "contributions/issues" / iid / "evidence/local"
    if folder.resolve() != folder:
        raise ValueError("refusing redirected evidence path")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def private_file(path):
    return open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600))


def summary_path(raw):
    if raw.stem == "legacy":
        raise ValueError("legacy is reserved for the historical evidence index")
    return raw.parent.parent / (raw.stem + ".summary.json")


def write_summary(raw, record):
    data = policy.encode(record)
    if not policy.valid(data):
        raise ValueError("unsupported summary fields, raw output retained locally")
    with summary_path(raw).open("xb") as out:
        out.write(data)


def reviewer_path(path):
    """Route older --out evidence/foo.json calls to local. Preserve external scratch runs."""
    path = Path(os.path.abspath(path))
    if any(path.is_relative_to(base) or path.resolve().is_relative_to(base)
           for base in (ROOT, data_dir.TOOLKIT)):
        match = re.fullmatch(r"contributions/issues/([0-9]+)/evidence/(?:local/)?([^/]+)\.json",
                             os.path.relpath(path, ROOT))
        if not match or not policy.LABEL.fullmatch(match[2]):
            raise ValueError("use the configured data directory: contributions/issues/<iid>/evidence/local/<label>.json")
        path = local(match[1]) / path.name
        if summary_path(path).exists() or (path.parent.parent / path.name).exists():
            raise ValueError("choose a fresh evidence label")
    if path.exists() or path.is_symlink():
        raise ValueError("choose a fresh local output file")
    return path


def review_summary(record):
    status = record["status"].split(" ", 1)[0]
    return dict(at=record["at"], base=record["base"], head=record["head"],
                role=record.get("role", "cold-read"), status=status if status in policy.STATUSES else "error",
                served=sorted(m for m in record["served"] if policy.MODEL.fullmatch(m)),
                claims=len(record.get("findings", record.get("candidates", []))),
                cost_usd_nominal=record.get("cost_usd_nominal"))


def save_review(path, record):
    summary = review_summary(record)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with private_file(path) as out:
            out.write((json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode())
        if path.is_relative_to(ROOT):
            write_summary(path, summary)
    return summary


def totals(path):
    """Recognize a single PHPUnit result or replay status. Never copy output text."""
    results = []
    with path.open("rb") as log:
        for line in log:
            line = line.strip()
            ok = re.fullmatch(rb"OK \(([0-9]{1,8}) tests?, ([0-9]{1,8}) assertions?\)", line)
            if ok:
                results.append(dict(tests=int(ok[1]), assertions=int(ok[2])))
            elif re.fullmatch(rb"Tests: [0-9]{1,8}(?:, (?:Assertions|Errors|Failures|Skipped): [0-9]{1,8})+\.", line):
                results.append({k.decode().lower(): int(v) for k, v in re.findall(rb"(\w+): (\d+)", line)})
            elif re.fullmatch(rb"HTTP [1-5][0-9]{2}", line):
                results.append(dict(http_status=int(line[-3:])))
    return results[0] if len(results) == 1 else {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("local", "capture"))
    parser.add_argument("iid")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        folder = local(args.iid)
    except ValueError as exc:
        parser.error(str(exc))
    if args.action == "local":
        print(folder)
        return 0
    if len(args.args) < 3 or args.args[1] != "--" or not policy.LABEL.fullmatch(args.args[0]):
        parser.error("capture IID LABEL -- COMMAND [ARGS...]")
    raw = folder / (args.args[0] + ".log")
    if raw.exists() or summary_path(raw).exists():
        parser.error("choose a new label for each run")
    with private_file(raw) as out:
        result = subprocess.run(args.args[2:], stdout=out, stderr=subprocess.STDOUT)
    record = dict(at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), exit_code=result.returncode,
                  **totals(raw))
    write_summary(raw, record)
    print(summary_path(raw).relative_to(ROOT), "exit", result.returncode)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
