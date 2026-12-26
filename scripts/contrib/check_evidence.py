#!/usr/bin/env python3
"""Validate staged evidence, or every commit in a CI range. Also runs as a standalone Git hook."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

LABEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
MODEL = re.compile(r"claude-(?:opus|fable|haiku|sonnet)-\d+-\d+(?:-\d{8})?")
ROLES = {"cold-read", "plan-review", "plan-vs-diff", "verify-claim", "review-diff",
         "final-adversarial", "confirmation"}
STATUSES = {"ok", "timeout", "limit", "error", "unavailable:login", "unavailable:cli",
            "invalid:canary", "invalid:tool", "invalid:missing-read", "invalid:fields",
            "invalid:budget", "invalid:leak", "invalid:model", "invalid:error", "invalid:no-findings-block"}
RAW = re.compile(r"/(?:\.env[^/]*|(?:env|environment|printenv)\.txt)$"
                 r"|\.(?:log|err|out|html?|har|body|jsonl|png|jpe?g|sql|dump|zip|gz)$", re.I)
# Only upgrade an exact copy of the previous standalone evidence hooks.
PRE_ARCHIVE_HOOK = "7716dc6f412707a2775740358c31bf34920957e20178b1d191c204e986d96b96"
MAX_ARCHIVE = 65536
RECORD = re.compile(r"(?:(?:LEDGER|GOAL|PLAN)(?:-round[0-9]+)?|IMPL-PLAN|MANUAL-TESTS|posted-[1-9])\.md")
TOTALS = {"tests", "assertions", "failures", "errors", "warnings", "skipped", "incomplete",
          "risky", "deprecations", "phpunit_deprecations", "phpunit_warnings"}


FINDINGS = "findings.json"
SEVERITIES = ("blocker", "should-fix", "note")
TIERS = ("small", "medium", "full", "delta")
PASSES = ("cold-read", "secondary", "final-adversarial", "second-audit", "confirmation", "plan-review")
PASS_STATUSES = ("ok", "failed", "skipped", "incomplete")
COUNTS = ("received", "confirmed", "changed")
CONTRIBUTIONS = ("found", "duplicate", "promoted", "corrected")
STATES = ("open", "fixed", "partly", "follow-up", "declined", "disputed", "withdrawn")


def encode(record):
    return (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def valid_archive(record):
    """One historical issue index. Only labels, enumerated outcomes and numeric observations."""
    captures = record.get("captures")
    if set(record) != {"captures", "records"} or not isinstance(captures, dict) or not captures:
        return False
    docs = record["records"]
    if not isinstance(docs, list) or not docs or not all(RECORD.fullmatch(d) for d in docs):
        return False
    for label, item in captures.items():
        if not LABEL.fullmatch(label) or not isinstance(item, dict):
            return False
        if set(item) - {"bytes", "phpunit", "reported_counts", "exits", "http", "pipelines", "killed_markers", "survived_markers"}:
            return False
        for key in ("bytes", "killed_markers", "survived_markers"):
            value = item.get(key, 0)
            if type(value) is not int or not 0 <= value < 10**9:
                return False
        if "bytes" not in item:
            return False
        for key in ("phpunit", "reported_counts", "exits", "http", "pipelines"):
            if key in item and not isinstance(item[key], list):
                return False
        for counts in item.get("phpunit", []) + item.get("reported_counts", []):
            if not isinstance(counts, dict) or not {"tests", "assertions"} <= counts.keys() <= TOTALS:
                return False
            if any(type(n) is not int or not 0 <= n < 10**8 for n in counts.values()):
                return False
        if any(type(n) is not int or not 0 <= n <= 255 for n in item.get("exits", [])):
            return False
        if any(type(n) is not int or not 100 <= n <= 599 for n in item.get("http", [])):
            return False
        if any(s not in ("success", "failed") for s in item.get("pipelines", [])):
            return False
    return True


def valid(data, archive=False):
    """No extension fields, nested payloads, duplicate keys or free text."""
    try:
        r = json.loads(data)
        if not isinstance(r, dict) or data != encode(r):
            return False
        if archive:
            return len(data) <= MAX_ARCHIVE and valid_archive(r)
        if len(data) > 2048:
            return False
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["at"]):
            return False
        if "exit_code" in r:
            counts = set(r) - {"at", "exit_code"}
            return (counts <= {"tests", "assertions", "errors", "failures", "skipped", "http_status"}
                    and all(type(r[k]) is int and 0 <= r[k] < 100000000 for k in counts)
                    and type(r["exit_code"]) is int and -255 <= r["exit_code"] <= 255)
        if set(r) != {"at", "head", "base", "role", "status", "served", "claims", "cost_usd_nominal"}:
            return False
        cost = r["cost_usd_nominal"]
        return (r["role"] in ROLES and r["status"] in STATUSES
                and all(re.fullmatch("[0-9a-f]{40}", r[k]) for k in ("base", "head"))
                and isinstance(r["served"], list) and all(MODEL.fullmatch(m) for m in r["served"])
                and (r["status"] != "ok" or bool(r["served"]))
                and type(r["claims"]) is int and 0 <= r["claims"] <= 100000
                and (cost is None or (type(cost) in (int, float) and math.isfinite(cost) and 0 <= cost < 10000)))
    except (KeyError, ValueError, TypeError, OverflowError, RecursionError):
        return False


def unique_keys(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate key")
    return record


def findings_problem(data, iid):
    """First schema problem in an issue's findings.json, or "". Ids, dates, counts and enumerated values only."""
    def need(ok, where):
        if not ok:
            raise ValueError(where)

    def fields(record, names, where):
        need(isinstance(record, dict) and set(record) == set(names.split()), where + ": fields must be " + names)

    def date(value):
        return isinstance(value, str) and re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", value)

    def number(value, top):
        return type(value) is int and 0 <= value <= top

    def choice(value, options):
        return isinstance(value, str) and value in options

    try:
        need(len(data) <= MAX_ARCHIVE, "file too large")
        r = json.loads(data, object_pairs_hook=unique_keys)
        fields(r, "schema issue rounds findings", "file")
        need(type(r["schema"]) is int and r["schema"] == 1, "schema must be 1")
        need(isinstance(r["issue"], str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}#\d{1,9}", r["issue"])
             and r["issue"].split("#")[1] == iid, "issue must be <project>#<folder id>")
        need(isinstance(r["rounds"], list) and r["rounds"] and isinstance(r["findings"], list), "rounds or findings missing")
        ran, posted = {}, {}
        for i, x in enumerate(r["rounds"]):
            where = "rounds[%d]" % i
            fields(x, "round mr head tier posted passes", where)
            need(number(x["round"], 99) and x["round"], where + ".round")
            need(isinstance(x["mr"], str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}!\d{1,9}", x["mr"]), where + ".mr")
            need(isinstance(x["head"], str) and re.fullmatch("[0-9a-f]{7,40}", x["head"]), where + ".head")
            need(choice(x["tier"], TIERS), where + ".tier")
            need(x["posted"] is None or date(x["posted"]), where + ".posted")
            key = x["round"], x["mr"]
            need(key not in ran, where + ": repeated round and mr")
            need(isinstance(x["passes"], list), where + ".passes")
            ran[key], posted[key] = {}, x["posted"]
            for p in x["passes"]:
                fields(p, "pass status " + " ".join(COUNTS), where + ".passes")
                need(choice(p["pass"], PASSES) and p["pass"] not in ran[key], where + ": unknown or repeated pass")
                need(choice(p["status"], PASS_STATUSES), where + ".status")
                need(all(p[c] is None or number(p[c], 999) for c in COUNTS), where + ": counts")
                ran[key][p["pass"]] = dict(p, listed=0)
        seen = set()
        for i, x in enumerate(r["findings"]):
            where = "findings[%d]" % i
            fields(x, "id mr severity passes notes state evidence verified checked", where)
            m = re.fullmatch(r"r([1-9]\d?)-[FN][1-9]\d?", x["id"]) if isinstance(x["id"], str) else None
            need(m and isinstance(x["mr"], str) and (int(m[1]), x["mr"]) in ran, where + ": id and mr must name a listed round")
            key = int(m[1]), x["mr"]
            need((x["id"], x["mr"]) not in seen, where + ": repeated id")
            seen.add((x["id"], x["mr"]))
            need(choice(x["severity"], SEVERITIES), where + ".severity")
            need(isinstance(x["passes"], dict) and all(choice(v, CONTRIBUTIONS) for v in x["passes"].values())
                 and list(x["passes"].values()).count("found") <= 1, where + ".passes: one found at most")
            for p, role in x["passes"].items():
                need(p == "driver" or ran[key].get(p, {}).get("status") in ("ok", "incomplete"),
                     where + ".passes: not a pass that ran in this round")
                if p != "driver" and role != "duplicate":
                    ran[key][p]["listed"] += 1
            need(isinstance(x["notes"], list) and all(number(n, 10**9) and n for n in x["notes"]), where + ".notes")
            need(posted[key] or not x["notes"], where + ".notes: round is not posted")
            need(choice(x["state"], STATES), where + ".state")
            need(isinstance(x["evidence"], list) and all(
                number(e, 10**9) and e or isinstance(e, str) and re.fullmatch("[0-9a-f]{7,40}", e) for e in x["evidence"]),
                where + ".evidence: note ids or commit ids")
            need(x["verified"] in (None, "us", "other"), where + ".verified")
            need(x["checked"] is None or date(x["checked"]), where + ".checked")
            need(x["state"] in ("open", "withdrawn") or (x["evidence"] and x["checked"]),
                 where + ": this state needs evidence and a checked date")
        for (n, mr), passes in ran.items():
            for name, p in passes.items():
                need(p["changed"] is None or p["listed"] <= p["changed"],
                     "round %d %s: %s lists more findings than changed" % (n, mr, name))
    except (ValueError, TypeError, RecursionError) as e:
        return str(e) or "invalid"
    return ""


def git(*args):
    return subprocess.check_output(["git", *args])


def allowed(path, mode, read):
    parts = path.split("/")
    if len(parts) < 4 or parts[0] != "contributions" or parts[1] not in ("issues", "reviews"):
        return True
    if parts[-1].lower() == FINDINGS:
        return (len(parts) == 4 and parts[1] == "issues" and parts[3] == FINDINGS and mode == "100644"
                and not findings_problem(read(), parts[2]))
    if parts[3] != "evidence":
        return not RAW.search(path) and not parts[3].endswith("-sync")
    suffix = ".summary.json"
    if (len(parts) != 5 or mode != "100644" or not parts[4].endswith(suffix)
            or not LABEL.fullmatch(parts[4][:-len(suffix)])):
        return False
    return valid(read(), archive=parts[4] == "legacy.summary.json")


def read_blob(oid):
    return git("cat-file", "blob", oid) if int(git("cat-file", "-s", oid)) <= MAX_ARCHIVE else b""


# The toolkit carries the schema. The private checkout only carries records.
RECORD_PATHS = ("contributions/issues", "contributions/reviews", "contributions/runs",
                "contributions/*-sprint-*.md", "contributions/history.md", "contributions/pre-initiative.md",
                "SPRINT-*-TODO.md", ".contrib-data-dir", ".contrib-data", ".contrib-replay-*", "profile",
                ".claude/skills/ai-sprint-radar/reference/expertise.md",
                ".claude/skills/ai-sprint-radar/reference/changelog.md", "scripts/contrib/.cache")


def check(*diff):
    changes = git(*diff, "--no-renames", "--raw", "--no-abbrev", "-z", "--diff-filter=d",
                  "--", *RECORD_PATHS).split(b"\0")
    if changes[0] and git("ls-files", "--", "contributions/README.md"):
        print("Blocked private contribution records in the toolkit. Check data_dir.py.", file=sys.stderr)
        return False
    for header, name in zip(changes[::2], changes[1::2]):
        _, mode, _, oid, _ = header.decode().split()
        if not allowed(os.fsdecode(name), mode, lambda: read_blob(oid)):
            print("Blocked evidence. Put raw captures under evidence/local/ and stage only generated "
                  "*.summary.json files. A findings.json must pass findings.py check. "
                  "See contributions/reference/evidence.md.", file=sys.stderr)
            return False
    return True


def install():
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    hook = Path(git("rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-commit").decode().strip())
    if hook != root / ".git/hooks/pre-commit" or hook.parent.resolve() != hook.parent:
        raise SystemExit("Custom hook directory or linked checkout. Existing hooks left untouched.")
    source = Path(__file__).read_bytes()
    if hook.is_symlink() or (hook.exists() and not hook.is_file()):
        raise SystemExit("Existing pre-commit hook differs. Chain the check manually.")
    current = hook.read_bytes() if hook.exists() else None
    if current is None:
        hook.parent.mkdir(exist_ok=True)
        with hook.open("xb") as out:
            out.write(source)
        hook.chmod(0o755)
    elif current != source:
        if hashlib.sha256(current).hexdigest() not in {
            PRE_ARCHIVE_HOOK, "8bd35db99df7945ce3e934974178194d79297941eb5f5be523df3e08b6517ea6",
            "fa534e97d97e4dde7d1084b3306e479d14e31e8e83159b83a31377efcc738451"
        }:
            raise SystemExit("Existing pre-commit hook differs. Chain the check manually.")
        with tempfile.TemporaryDirectory(dir=hook.parent) as tmp:
            new = Path(tmp) / "pre-commit"
            new.write_bytes(source)
            new.chmod(0o755)
            if hook.is_symlink() or hook.read_bytes() != current:
                raise SystemExit("Pre-commit hook changed during upgrade.")
            os.replace(new, hook)
    if not os.access(hook, os.X_OK):
        raise SystemExit("Pre-commit hook is not executable.")
    print("Evidence check installed for this checkout.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--install", action="store_true")
    group.add_argument("--range", nargs=2, metavar=("BASE", "HEAD"))
    args = parser.parse_args()
    if args.install:
        install()
    elif args.range:
        base, head = args.range
        if not all(re.fullmatch("[0-9a-f]{40}", x) for x in (base, head)):
            parser.error("expected full commit IDs")
        revisions = head if base == "0" * 40 else base + ".." + head
        for rev in git("rev-list", revisions).decode().splitlines():
            # Compare merges with the first parent. Scan even captures deleted in a later commit.
            if not check("diff-tree", "-r", "--root", "--no-commit-id", "--diff-merges=first-parent", rev):
                print("Rejected commit", rev, file=sys.stderr)
                return 1
    else:
        return int(not check("diff", "--cached"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
