#!/usr/bin/env python3
"""Relative markdown links across skills, prompts, templates, references, and root docs (incl. README.md) must resolve."""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
files = list((ROOT / ".claude/skills").rglob("*.md")) + list((ROOT / ".github/prompts").glob("*.md")) + list((ROOT / "contributions").glob("*.md")) \
    + list((ROOT / "contributions/templates").glob("*.md")) + list((ROOT / "contributions/reference").glob("*.md")) + [ROOT / p for p in ("README.md", "CLAUDE.md", "AGENTS.md", "REVIEWERS.md")]
bad = 0
for f in files:
    if not f.exists():
        continue
    for m in re.finditer(r"\]\(([^)#\s]+)(#[^)]*)?\)", f.read_text()):
        t = m.group(1)
        if t.startswith(("http://", "https://", "mailto:")):
            continue
        if not (f.parent / unquote(t)).resolve().exists():  # %20 in a path is a space on disk
            bad += 1; print("BROKEN %s: %s" % (f.relative_to(ROOT), t))
print("broken links: %d" % bad)
sys.exit(1 if bad else 0)
