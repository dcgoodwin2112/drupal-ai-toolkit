#!/usr/bin/env python3
"""Read a small MR from pinned Git objects. No fetch, checkout, logs or records."""
import argparse
from pathlib import Path
import subprocess
import sys

LIMIT = 48_000


def snapshot(repo, base, head):
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(repo), *args], stderr=subprocess.PIPE)

    def resolve(ref):
        return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()

    if Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() != repo.resolve():
        raise ValueError("specify the module repository root")
    target, tip = resolve(base), resolve(head)
    common = git("merge-base", target, tip).decode().strip()
    dirty = git("status", "--porcelain=v1", "-z")
    yield f"Target {target}\nHead {tip}\nMerge base {common}\nCheckout {resolve('HEAD')}"
    yield "Working tree differs. Reading pinned objects only." if dirty else "Working tree clean"
    options = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames"]
    changed = git(*options, "--name-only", "-z", common, tip, "--").split(b"\0")[:-1]
    if len(changed) > 8:
        raise ValueError("more than eight paths, use a scoped review")
    # Do not send binary blobs, generated bundles or large diffs through the helper.
    if any(len(name) > 512 for name in changed):
        raise ValueError("unusually long path, inspect locally")
    objects = []
    for raw in changed:
        path = raw.decode("utf-8")
        yield "Changed " + repr(path)
        for label, sha in (("base", common), ("head", tip)):
            spec = sha + ":" + path
            if not git("ls-tree", "-z", sha, "--", ":(literal)" + path):
                yield f"{label} absent"
                continue
            if git("cat-file", "-t", spec).strip() != b"blob" or int(git("cat-file", "-s", spec)) > LIMIT:
                raise ValueError("submodule or large file, inspect locally")
            if label == "head":
                objects.append((path, spec))
    if not changed:
        return
    diff = git(*options, "--no-color", common, tip, "--")
    if len(diff) > LIMIT:
        raise ValueError("large diff, inspect selected paths instead")
    yield diff.decode()
    remaining = LIMIT - len(diff)
    for path, spec in objects:
        data = git("cat-file", "blob", spec)
        if b"\0" in data or len(data) > remaining:
            yield f"Skipped {path!r}. Inspect separately before claiming coverage."
            continue
        remaining -= len(data)
        yield "Head " + repr(path)
        for line, text in enumerate(data.decode().splitlines(), 1):
            yield f"{line:5}  {text}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", type=Path)
    parser.add_argument("base")
    parser.add_argument("head")
    args = parser.parse_args()
    try:
        for line in snapshot(args.module, args.base, args.head):
            print(line)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("Snapshot incomplete:", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
