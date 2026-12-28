#!/usr/bin/env python3
"""Resolve the records workspace independently of the toolkit and invocation directory."""
import argparse
import os
from pathlib import Path

TOOLKIT = Path(__file__).resolve().parents[2]


def resolve(toolkit=TOOLKIT, *, use_env=True):
    pointer = toolkit / ".contrib-data-dir"
    setting = os.environ.get("CONTRIB_DATA_DIR") if use_env else None
    if setting is None and (pointer.exists() or pointer.is_symlink()):
        if pointer.is_symlink() or not pointer.is_file():
            raise SystemExit("Expected a regular .contrib-data-dir file")
        setting = pointer.read_text().strip()
    default = toolkit / ".contrib-data"
    if setting is None:
        if default.is_symlink():
            raise SystemExit("Use .contrib-data-dir instead of a symlink")
        root = default
    else:
        if not setting.strip() or len(setting.splitlines()) != 1:
            raise SystemExit("Expected one non-empty contribution data directory")
        root = (toolkit / Path(setting).expanduser()).resolve()
        # Eval cases use a single disposable checkout for both trees.
        if root.is_relative_to(toolkit) and not (root == toolkit and os.getenv("EVAL_DDEV_DIR")):
            raise SystemExit("Choose a contribution directory outside the toolkit")
        if not (root / "contributions").is_dir():
            raise SystemExit("Configured contribution workspace unavailable (expected contributions/)")
    for name in ("contributions", "profile", ".cache", "contributions/issues", "contributions/runs"):
        if (root / name).is_symlink():
            raise SystemExit("Refusing a linked records directory: " + name)
    return root


def tracking_root(toolkit=TOOLKIT):
    """A fresh hook process must see the same external records without shell overrides."""
    root = resolve(toolkit, use_env=False)
    if root.is_relative_to(toolkit):
        raise SystemExit("Tracking requires .contrib-data-dir pointing to a separate private records workspace.")
    if root != resolve(toolkit):
        raise SystemExit("CONTRIB_DATA_DIR and .contrib-data-dir disagree; tracking disabled.")
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", action="store_true", help="create the default ignored workspace if needed")
    args = parser.parse_args()
    root = resolve()
    if args.init:
        root.mkdir(mode=0o700, exist_ok=True)
        (root / "contributions").mkdir(mode=0o700, exist_ok=True)
    print(root)


if __name__ == "__main__":
    main()
