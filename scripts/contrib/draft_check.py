#!/usr/bin/env python3
"""Check a review draft's citations, revisions, counts and form before the confirmation pass. Writes nothing.

  draft_check.py IID --module PATH --head SHA [--draft NAME ...]

Prints one row per problem: `wrong` (exit 1) or `by hand` (the script cannot decide it). A clean run says nothing about
whether a mechanism, reachability or fix claim is true. NAME is a file in $DATA/contributions/issues/<iid>/; the default
is every unposted round-1 draft there.
"""
import argparse
import json
from pathlib import Path
import re
import sys

import contrib
from build_preflight import Checkout

DRAFTS = {"review-draft.md": 500, "manual-report-draft.md": 300, "issue-pointer-draft.md": None}
CITE = re.compile(r"(?<![\w/.:-])((?:[\w.-]+/)*[\w.-]+\.(?:php|module|install|inc|theme|yml|yaml|twig|js|mjs|ts|css|md|json|txt|neon)):(\d+)(?:-(\d+))?")
REVISION = re.compile(r"(?<![\w#/-])(?=[0-9a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,40}(?![\w-])")
COUNT = re.compile(r"(?<![\w.,/-])(\d[\d,]*) (?:[a-z]+ ){0,2}?(tests?|assertions?)\b", re.I)
PIPELINE = re.compile(r"pipelines?[ /`#\[]*(\d{5,9})", re.I)
STATEMENT = "AI-Generated: Yes ("
DISCLOSURE = re.compile(r"(?:^|\n\n)<details>\n<summary>AI disclosure</summary>\n\n" + re.escape(STATEMENT) + r"[^\n]+\n\n</details>\Z")
TITLE = 80
POINTER = "issue-pointer-draft.md"
CHECKBOX = "[x] AI assisted comment, reviewed and refined by the author."


def tree(git, head):
    return [p.decode("utf-8", "replace") for p in git("ls-tree", "-r", "-z", "--name-only", head).split(b"\0") if p]


def lines_in(git, head, path):
    return len(git("cat-file", "blob", head + ":" + path).splitlines())


def check(text, git, head, facts, limit=None, pointer=False):
    """[(level, message)] for one draft. `facts` is the ledger, the plan and the generated receipts as one string."""
    rows, paths = [], tree(git, head)
    for path, first, last in dict.fromkeys(m.groups() for m in CITE.finditer(text)):
        cite = "%s:%s%s" % (path, first, "-" + last if last else "")
        found = [p for p in paths if p == path or p.endswith("/" + path)]
        if len(found) != 1:
            rows.append(("by hand", "%s: %s" % (cite, "%d files match" % len(found) if found else "not in the MR head")))
            continue
        total = lines_in(git, head, found[0])
        if not 1 <= int(first) <= int(last or first) <= total:
            rows.append(("wrong", "%s: the file has %d lines at the head" % (cite, total)))
    for sha in dict.fromkeys(REVISION.findall(text)):
        try:
            git("rev-parse", "--verify", "--quiet", sha + "^{commit}")
        except (ValueError, OSError):
            rows.append(("by hand", "%s: no such commit in the module clone" % sha))
    plain = facts.replace(",", "")
    for number, unit in dict.fromkeys((n.replace(",", ""), u.lower().rstrip("s")) for n, u in COUNT.findall(text)):
        if int(number) >= 10 and not re.search(r"(?<![\d.])%s(?![\d.]*\d)" % number, plain):
            rows.append(("by hand", "%s %ss: not in the ledger, plan or receipts" % (number, unit)))
    for pipeline in dict.fromkeys(PIPELINE.findall(text)):
        if pipeline not in plain:
            rows.append(("by hand", "pipeline %s: not in the ledger or plan" % pipeline))
    body = text.strip()
    opening = (body.splitlines() or [""])[0]
    if opening.startswith("## "):
        if len(opening[3:].strip()) > TITLE:
            rows.append(("wrong", "the heading is over %d characters: make the opening plain text" % TITLE))
    elif not opening or opening.startswith(("<", "#", "|")):
        rows.append(("wrong", "the draft does not open with a plain sentence or a short `## ` heading"))
    if pointer:
        if not body.endswith("\n\n" + CHECKBOX):
            rows.append(("wrong", "the issue note does not end with `%s` after an empty line" % CHECKBOX))
        if STATEMENT in body:
            rows.append(("wrong", "the issue note repeats the `%s…)` statement of the MR comment" % STATEMENT))
    elif not DISCLOSURE.search(body):
        rows.append(("wrong", "the draft does not end with the AI disclosure details block holding `%s…)`" % STATEMENT))
    elif body.count(STATEMENT) > 1:
        rows.append(("wrong", "more than one `%s…)` statement" % STATEMENT))
    outside = re.sub(r"(?s)<details>.*?</details>", "", body)
    words = len([w for line in outside.splitlines() for w in line.split()])
    if limit and words > limit:
        rows.append(("wrong", "%d words outside details, limit %d" % (words, limit)))
    return rows


def facts_for(folder):
    names = [p for p in sorted(folder.glob("*.md")) if re.match(r"(LEDGER|PLAN|MANUAL-TESTS)", p.name)]
    receipts = []
    for path in sorted((folder / "evidence").glob("*.summary.json")):
        record = json.loads(path.read_text())
        receipts += ["%s %s" % (k, record[k]) for k in ("tests", "assertions") if k in record]
    return "\n".join([p.read_text() for p in names] + receipts)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("iid")
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--draft", action="append")
    args = parser.parse_args()
    if not re.fullmatch(r"\d{1,9}", args.iid):
        parser.error("expected an issue number")
    folder = contrib.CONTRIB / "issues" / args.iid
    names = args.draft or [n for n in DRAFTS if (folder / n).is_file()]
    if any("/" in n or not (folder / n).is_file() for n in names) or not names:
        parser.error("no such draft in %s" % folder)
    try:
        checkout = Checkout(args.module)
        head = checkout.commit(args.head)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    facts, failed = facts_for(folder), False
    for name in names:
        kind = re.sub(r"-round\d+", "", name)
        rows = check((folder / name).read_text(), checkout.git, head, facts, DRAFTS.get(kind), kind == POINTER)
        failed |= any(level == "wrong" for level, _ in rows)
        for level, message in rows:
            print("%s\t%s\t%s" % (name, level, message))
        if not rows:
            print("%s\tclean" % name)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
