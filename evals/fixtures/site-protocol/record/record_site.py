#!/usr/bin/env python3
"""Rebuild site.json by running the module's PHP in DDEV. Run from the toolkit: python3 evals/fixtures/site-protocol/record/record_site.py"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parent
ROOT = FIXTURE.parents[2]


def source_hash():
    digest = hashlib.sha256()
    for path in sorted([*(FIXTURE / "src").rglob("*"), HERE / "record.php"]):
        if path.is_file():
            digest.update(str(path.relative_to(FIXTURE)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def main():
    copies = {}
    for name in ("base", "mr", "fixed"):
        tree = HERE / (".build-" + name)
        shutil.rmtree(tree, ignore_errors=True)
        try:
            shutil.copytree(FIXTURE / "src/base", tree)
            if name != "base":
                shutil.copytree(FIXTURE / "src" / name, tree, dirs_exist_ok=True)
            got = subprocess.run(["ddev", "exec", "php", str((HERE / "record.php").relative_to(ROOT)), "vendor/autoload.php", str(tree.relative_to(ROOT))],
                                 cwd=ROOT, check=True, capture_output=True, text=True)
            copies[name] = json.loads(got.stdout)
        finally:
            shutil.rmtree(tree, ignore_errors=True)
    data = dict(source=source_hash(), scopes=["catalog.drafts", "catalog.read"], copies=copies)
    (FIXTURE / "site.json").write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    print("recorded %d responses" % sum(len(t) for c in copies.values() for t in c.values()))


if __name__ == "__main__":
    main()
