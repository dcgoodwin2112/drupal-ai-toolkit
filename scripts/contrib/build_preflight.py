#!/usr/bin/env python3
"""Read local build facts from one trusted module checkout and a pinned base."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CI_LIMIT = 65536
MAX_PATH = 240


def bounded(entries, limit):
    """Keep a complete count even when a path or list is too long to print."""
    rows = [row for row in entries[:limit] if len(row.get("path", "")) <= MAX_PATH]
    return dict(total=len(entries), truncated=len(rows) != len(entries), items=rows)


class Checkout:
    def __init__(self, module):
        self.module = module.resolve(strict=True)
        # Ignore inherited repository overrides, tracing, global filters and credentials.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        # Preserve a user-defined global ignore file without enabling external filters.
        excludes = subprocess.run(["git", "config", "--global", "--includes", "--path", "--get", "core.excludesFile"],
                                  cwd=self.module, env=self.env, capture_output=True, timeout=5)
        if excludes.returncode not in (0, 1) or excludes.stderr:
            raise ValueError("cannot resolve global excludes")
        self.options = []
        if excludes.returncode == 0:
            self.options = ["-c", "core.excludesFile=" + os.fsdecode(excludes.stdout.removesuffix(b"\n"))]
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C",
                        GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0",
                        GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
        if not (self.module / ".git").exists():
            raise ValueError("specify the module checkout root")
        if self.git("rev-parse", "--show-toplevel").removesuffix(b"\n") != os.fsencode(self.module):
            raise ValueError("specify the module checkout root")
        self.git_dir = Path(os.fsdecode(self.git("rev-parse", "--absolute-git-dir").removesuffix(b"\n")))
        # A status scan can invoke a configured clean filter on modified files.
        keys = self.git("config", "--name-only", "--null", "--list").lower().split(b"\0")
        if b"extensions.partialclone" in keys or any(k.endswith(b".promisor") for k in keys):
            raise ValueError("partial clone requires manual inspection")
        if any(k.startswith(b"filter.") and k.endswith((b".process", b".clean")) for k in keys):
            raise ValueError("local Git filters require manual inspection")

    def git(self, *args):
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
             "-c", "core.warnAmbiguousRefs=true", *self.options, "-C", str(self.module), *args], env=self.env, capture_output=True, timeout=15)
        # Ambiguous short ref names may succeed with a warning. Never echo raw Git diagnostics.
        if b"dubious ownership" in result.stderr:
            raise ValueError("checkout ownership requires manual verification")
        if result.returncode or result.stderr:
            raise ValueError("Git inspection failed or warned; verify checkout and use a full ref or SHA")
        return result.stdout

    def commit(self, ref):
        return self.git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()

    def state(self):
        markers = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START",
                   "rebase-apply", "rebase-merge", "sequencer", "index.lock")
        if any((self.git_dir / marker).exists() for marker in markers):
            raise ValueError("Git operation in progress requires manual inspection")
        head = self.commit("HEAD")
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD").decode().removesuffix("\n")
        # Avoid a false clean result or entering a separately configured checkout.
        for entry in self.git("ls-files", "-v", "--stage", "-z").split(b"\0"):
            if entry[:1].islower() or entry.startswith(b"S "):
                raise ValueError("hidden index changes require manual inspection")
            if entry[2:9] == b"160000 ":
                raise ValueError("submodules require manual inspection")
        raw = self.git("status", "--porcelain=v1", "-z", "--no-renames", "--ignore-submodules=none",
                       "--untracked-files=all")
        if len(branch) > MAX_PATH:
            raise ValueError("branch name requires manual inspection")
        return head, branch, raw

    def ci(self, base):
        path = ".gitlab-ci.yml"
        entry = self.git("ls-tree", "-z", base, "--", path)
        if not entry:
            return {"state": "absent"}
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            return {"state": "not_regular"}
        spec = base + ":" + path
        if int(self.git("cat-file", "-s", spec)) > CI_LIMIT:
            return {"state": "oversize"}
        raw = self.git("cat-file", "blob", spec)
        if b"\0" in raw:
            return {"state": "binary"}
        # Literal hints only. Preserve repeated keys and line order, never evaluate YAML.
        hits = []
        for n, line in enumerate(raw.decode().split("\n"), 1):
            match = re.fullmatch(r"""\s*(OPT_IN_TEST_[A-Z0-9_]{1,80}):[ \t]*(['"]?)([01])\2\s*(?:#.*)?""", line)
            if match:
                hits.append(dict(line=n, key=match[1], value=int(match[3])))
        return dict(state="scanned", literal_candidates=bounded(hits, 24))


def inspect(module, base):
    repo = Checkout(module)
    pinned = repo.commit(base)
    before = repo.state()
    head, branch, raw = before
    changes = [dict(status=os.fsdecode(row[:2]), path=os.fsdecode(row[3:]))
               for row in raw.split(b"\0") if row]
    paths = repo.git("ls-tree", "-rz", "--name-only", pinned, "--").split(b"\0")
    inventory = [dict(path=os.fsdecode(path)) for path in paths if path]
    files = bounded(inventory, 60)
    if files["truncated"]:
        roots = sorted({item["path"].partition("/")[0] for item in inventory})
        files["top_level"] = bounded([dict(path=x) for x in roots], 30)
    ci = repo.ci(pinned)
    if before != repo.state() or pinned != repo.commit(base):
        raise ValueError("checkout or base changed during inspection")
    return dict(head=head, branch=None if branch == "HEAD" else branch, base=pinned,
                dirty=bool(changes), changes=bounded(changes, 24), base_files=files,
                base_ci=ci, host_path={x: shutil.which(x) is not None for x in ("php", "composer", "ddev")},
                toolkit_bin={x: os.access(ROOT / "vendor/bin" / x, os.X_OK) and
                             (ROOT / "vendor/bin" / x).is_file() for x in ("phpunit", "phpcs", "phpstan")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", type=Path)
    parser.add_argument("base", help="local base ref or commit")
    args = parser.parse_args()
    try:
        report = inspect(args.module, args.base)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        print("Preflight incomplete. Check paths, Git and source encoding locally.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Preflight incomplete. {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
