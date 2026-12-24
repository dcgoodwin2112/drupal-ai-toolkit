#!/usr/bin/env python3
"""Install or check the Git-side Codex push gate in project checkouts."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import data_dir

ROOT = data_dir.TOOLKIT
HOOK = Path(__file__).with_name("codex-pre-push")
# Only the exact project-provided blanket-deny version is eligible for upgrade.
LEGACY_SHA256 = "e74481958f6956f41e5860fef96e8cc5a941758ef995a757d4ae80172d7e666e"


def repositories(root):
    yield root
    records = data_dir.resolve(root)
    if records != root and (records / ".git").exists():
        yield records
    modules = root / "web/modules/contrib"
    if modules.resolve() != modules:
        raise ValueError("refusing to follow a redirected modules directory")
    for dotgit in sorted(modules.glob("*/.git")):
        if not dotgit.parent.is_symlink():
            yield dotgit.parent


def guard(repo, install=False):
    """Only use a checkout's default private hooks directory, never a global hooksPath."""
    git = ["git", "-C", str(repo)]
    path = Path(subprocess.check_output(
        git + ["rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push"],
        text=True).strip())
    if path != repo / ".git/hooks/pre-push" or path.parent.resolve() != path.parent:
        raise ValueError("custom hooks directory or linked checkout; inspect the primary checkout")
    expected = HOOK.read_bytes()
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("existing pre-push hook differs; left untouched")
    current = path.read_bytes() if path.exists() else None
    if current != expected:
        if current is not None and hashlib.sha256(current).hexdigest() != LEGACY_SHA256:
            raise ValueError("existing pre-push hook differs; left untouched")
        if not install:
            raise ValueError("missing or outdated pre-push hook; run --install")
        path.parent.mkdir(exist_ok=True)
        # Publish complete, standalone copies. Never follow the current branch
        # or replace an unknown hook during a managed upgrade.
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            new = Path(tmp) / "pre-push"
            new.write_bytes(expected)
            new.chmod(0o755)
            if current is None:
                os.link(new, path)
            elif path.is_symlink() or path.read_bytes() != current:
                raise ValueError("pre-push hook changed during upgrade; left untouched")
            else:
                os.replace(new, path)
    if not os.access(path, os.X_OK):
        raise ValueError("pre-push is not executable; left untouched")
    # Exercise Git's own dispatch without contacting a remote or updating refs.
    for url, allow in [("git@github.com:example/sample.git", False),
                       ("https://github.com/example/sample.git", False)]:
        probe = subprocess.run(git + ["hook", "run", "pre-push", "--", "probe", url],
                               env=dict(os.environ, CODEX_THREAD_ID="gate-check"),
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if (probe.returncode == 0) != allow or (not allow and "push-gate (Git)" not in probe.stderr):
            raise ValueError("Git did not enforce the Codex pre-push destination policy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="install missing or upgrade known old hooks, then check")
    args = parser.parse_args()
    failed = False
    try:
        for repo in repositories(ROOT):
            label = repo.relative_to(ROOT) if repo.is_relative_to(ROOT) else "private records"
            try:
                guard(repo, args.install)
                print("protected", label)
            except (ValueError, OSError, subprocess.CalledProcessError) as exc:
                print("unchecked", label, exc, file=sys.stderr)
                failed = True
    except ValueError as exc:
        print(exc, file=sys.stderr)
        failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
