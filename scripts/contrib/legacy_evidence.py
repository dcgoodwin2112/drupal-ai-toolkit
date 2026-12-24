#!/usr/bin/env python3
"""Extract fixed fields from legacy captures and verify the local copies independently of Git."""
import hashlib
import json
from pathlib import Path
import re
import sys

import check_evidence as policy
import evidence

# Keep observations in source order. Multiple suites, mutations and reruns can
# overlap. Never sum them or infer a pass, exit status or execution date.
PHPUNIT = re.compile(
    r"Tests: [0-9]{1,8}, Assertions: [0-9]{1,8}"
    r"(?:, (?:Errors|Failures|Skipped|Incomplete|Risky|(?:PHPUnit )?(?:Warnings|Deprecations)): [0-9]{1,8})*\."
)
OK = re.compile(r"OK \(([0-9]{1,8}) tests?, ([0-9]{1,8}) assertions?\)")
PINNED = re.compile(r"Pinned .+ [a-f0-9]{40}: exit (\d+); (\d+) tests, (\d+) assertions, (\d+) deprecations\.")
REPORTED = re.compile(r"\b([0-9]{1,8}|one|two|three) tests?, ([0-9]{1,8}) assertions?\b", re.I)


def label(relative):
    return re.sub("[^a-z0-9_-]+", "-", str(relative).lower()).strip("-")


def observations(path, data):
    result = {"bytes": len(data)}
    if path.suffix not in (".txt", ".log", ".md", ".tsv"):
        return result
    for line in data.decode(errors="replace").splitlines():
        line = line.strip()
        ok = OK.fullmatch(line)
        pinned = PINNED.fullmatch(line)
        report = PHPUNIT.match(re.sub("^(base|head) ", "", line))
        if ok:
            result.setdefault("phpunit", []).append(dict(tests=int(ok[1]), assertions=int(ok[2])))
        elif pinned:
            result.setdefault("exits", []).append(int(pinned[1]))
            result.setdefault("phpunit", []).append(dict(tests=int(pinned[2]), assertions=int(pinned[3]),
                                                          deprecations=int(pinned[4])))
        elif report:
            values = re.findall(r"([A-Za-z ]+): ([0-9]+)", report[0])
            result.setdefault("phpunit", []).append({k.strip().lower().replace(" ", "_"): int(v)
                                                      for k, v in values})
        elif "summary" in path.stem or path.suffix == ".md" or "totals" in path.stem:
            # Prose can mention the same test more than once. Keep these separate.
            for tests, assertions in REPORTED.findall(re.sub(r"(?<=\d),(?=\d{3}\b)", "", line)):
                number = {"one": 1, "two": 2, "three": 3}.get(tests.lower(), tests)
                result.setdefault("reported_counts", []).append(dict(tests=int(number), assertions=int(assertions)))
        if code := re.fullmatch(r"(?:exit|rc)[= ]([0-9]{1,3})", line):
            if int(code[1]) <= 255:
                result.setdefault("exits", []).append(int(code[1]))
        elif re.fullmatch(r"HTTP [1-5][0-9]{2}", line):
            result.setdefault("http", []).append(int(line[-3:]))
        elif line.startswith("pipeline\t"):
            fields = line.split("\t")
            if len(fields) >= 4 and fields[3] in ("success", "failed"):
                result.setdefault("pipelines", []).append(fields[3])
        if "mutat" in str(path).lower():
            for word in ("killed", "survived"):
                if re.search(r"\b" + word + r"\b", line, re.I):
                    key = word + "_markers"
                    result[key] = result.get(key, 0) + 1
    return result


def archive(folder, records, checksums=None):
    captures = {}
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise ValueError("unexpected link in private archive")
        if not path.is_file():
            continue
        relative = path.relative_to(folder)
        key = label(relative)
        if key in captures:
            raise ValueError("duplicate capture label")
        data = path.read_bytes()
        if checksums is not None:
            checksums[str(relative)] = hashlib.sha256(data).hexdigest()
        captures[key] = observations(relative, data)
    data = policy.encode({"captures": captures, "records": records})
    if not policy.valid(data, archive=True):
        raise ValueError("invalid legacy index")
    return data


def verify(root):
    """Check retained metadata against private inputs without printing raw findings."""
    folders = files = receipts = 0
    issues = root / "contributions/issues"
    indexes = {p.parent for p in issues.glob("*/evidence/legacy.summary.json")}
    if indexes != {p.parent.parent for p in issues.glob("*/evidence/local/legacy-sha256.json")}:
        raise ValueError("local checksum files and issue indexes differ")
    for directory in sorted(indexes):
        index = directory / "legacy.summary.json"
        folders += 1
        folder = index.parent / "local/legacy"
        hashes = {}
        data = index.read_bytes()
        if not policy.valid(data, archive=True):
            raise ValueError("invalid legacy summary")
        records = json.loads(data)["records"]
        if not all((index.parents[1] / name).is_file() for name in records):
            raise ValueError("missing review document for issue " + index.parents[1].name)
        if (folder.resolve() != folder or archive(folder, records, hashes) != data
                or hashes != json.loads((folder.parent / "legacy-sha256.json").read_bytes())):
            raise ValueError("capture mismatch for issue " + index.parents[1].name)
        files += len(json.loads(index.read_bytes())["captures"])
        for path in folder.glob("*.json"):
            try:
                record = json.loads(path.read_bytes())
            except ValueError:
                continue  # Some older probe outputs have non-JSON prefixes.
            if not isinstance(record, dict) or "served" not in record:
                continue
            data = (index.parent / (path.stem + ".summary.json")).read_bytes()
            actual = json.loads(data)
            expected = evidence.review_summary(record)
            for key in ("base", "head"):
                if not actual[key].startswith(expected[key]):
                    raise ValueError("review revision mismatch")
                expected[key] = actual[key]
            if not policy.valid(data) or expected != actual:
                raise ValueError("review summary mismatch")
            receipts += 1
    if not folders:
        raise ValueError("no legacy summaries found")
    return folders, files, receipts


if __name__ == "__main__":
    try:
        print("Verified %d issue indexes, %d local captures and %d review receipts." % verify(evidence.ROOT))
    except (OSError, ValueError) as exc:
        print("Legacy verification incomplete:", exc, file=sys.stderr)
        sys.exit(1)
