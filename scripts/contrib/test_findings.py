#!/usr/bin/env python3
"""Offline tests for findings.py and the findings.json commit check. Run: python3 scripts/contrib/test_findings.py"""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_evidence as policy  # noqa: E402
import findings  # noqa: E402

IID = "9100001"


def ran(name, received=2, confirmed=1, changed=0, status="ok"):
    return {"pass": name, "status": status, "received": received, "confirmed": confirmed, "changed": changed}


def finding(fid="r1-F1", **kw):
    return dict({"id": fid, "mr": "ai!71001", "severity": "should-fix", "passes": {"driver": "found"}, "notes": [500],
                 "state": "open", "evidence": [], "verified": None, "checked": None}, **kw)


def record(*found, passes=None, posted="2026-10-01", tier="full"):
    return {"schema": 1, "issue": "ai#" + IID, "findings": list(found),
            "rounds": [{"round": 1, "mr": "ai!71001", "head": "a" * 40, "tier": tier, "posted": posted,
                        "passes": passes if passes is not None else [ran("second-audit", changed=1), ran("cold-read", changed=1)]}]}


def problem(r, iid=IID):
    return policy.findings_problem(json.dumps(r).encode(), iid)


class FormatTests(unittest.TestCase):
    def test_valid_records(self):
        fixed = finding(state="fixed", evidence=[501, "3248b33"], verified="us", checked="2026-10-09",
                        passes={"second-audit": "found", "cold-read": "duplicate"})
        self.assertEqual("", problem(record(fixed)))
        self.assertEqual("", problem(record()))
        self.assertEqual("", problem(record(finding(notes=[]), posted=None)))

    def test_rejected_values(self):
        cases = {
            "free text field": dict(title="PRIVATE"), "bad id": dict(id="F1"), "unlisted round": dict(id="r2-F1"),
            "unlisted mr": dict(mr="ai!71002"), "severity": dict(severity="major"), "pass that did not run": dict(passes={"secondary": "found"}),
            "contribution": dict(passes={"driver": "helped"}), "two first finders": dict(passes={"driver": "found", "cold-read": "found"}),
            "state": dict(state="done"), "state without evidence": dict(state="fixed", checked="2026-10-09"),
            "state without date": dict(state="fixed", evidence=[501]), "text as evidence": dict(evidence=["PRIVATE"]),
            "boolean note": dict(notes=[True]), "verifier": dict(verified="someone"), "date": dict(checked="2026-13-01"),
            "unhashable": dict(severity=[]),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.assertNotEqual("", problem(record(finding(**change))))

    def test_rejected_records(self):
        self.assertNotEqual("", problem(record(finding()), "9100002"))
        self.assertNotEqual("", problem(record(finding(), finding())))
        self.assertNotEqual("", problem(record(finding(), posted=None)), "notes on an unposted round")
        self.assertNotEqual("", problem(record(passes=[ran("cold-read"), ran("cold-read")])))
        self.assertNotEqual("", problem(record(passes=[ran("cold-read", received=-1)])))
        failed = record(finding(passes={"cold-read": "found"}), passes=[ran("cold-read", None, None, None, "failed")])
        self.assertNotEqual("", problem(failed), "a failed pass cannot contribute")
        self.assertIn("more findings than changed", problem(record(finding(passes={"cold-read": "found"}), passes=[ran("cold-read")])))
        twice = record()
        twice["rounds"] *= 2
        self.assertNotEqual("", problem(twice))
        text = json.dumps(record()).replace('"schema": 1', '"schema": "PRIVATE", "schema": 1')
        self.assertIn("duplicate key", policy.findings_problem(text.encode(), IID))
        for raw in (b"", b"[]", b"null", b"\xff", b"[" * 60000, b" " * (policy.MAX_ARCHIVE + 1)):
            self.assertNotEqual("", policy.findings_problem(raw, IID))


class SummaryTests(unittest.TestCase):
    def summary(self, *records, today="2026-10-31"):
        for r in records:
            self.assertEqual("", problem(r))
        return findings.summarize([(IID, r) for r in records], today)

    def test_overlapping_credit_counts_one_finding(self):
        out = self.summary(record(finding(state="fixed", evidence=[501], checked="2026-10-09", verified="us",
                                          passes={"second-audit": "found", "cold-read": "duplicate"})))
        self.assertEqual((1, 1, 1), (out["posted"], out["acted_on"], out["verified"]))
        rows = {r["pass"]: r for r in out["passes"]}
        self.assertEqual((1, 0, 1), tuple(rows["second-audit"][k] for k in ("found", "duplicate", "acted_on")))
        self.assertEqual((0, 1, 1), tuple(rows["cold-read"][k] for k in ("found", "duplicate", "acted_on")))

    def test_unverified_and_unposted_and_recent(self):
        claimed = finding(state="fixed", evidence=[501], checked="2026-10-09")
        out = self.summary(record(claimed, finding("r1-N1", severity="note"), finding("r1-N2", notes=[])))
        self.assertEqual((2, 1, 1, 0, 0), tuple(out[k] for k in ("posted", "unposted", "acted_on", "verified", "open_recent")))
        self.assertEqual({"should-fix": {"fixed": 1}, "note": {"open": 1}}, out["states"])
        self.assertEqual(1, self.summary(record(finding()), today="2026-10-14")["open_recent"])
        self.assertEqual(0, self.summary(record(finding()), today="2026-10-15")["open_recent"])

    def test_runs_without_findings_and_failures_stay_in_the_totals(self):
        quiet = record(passes=[ran("second-audit", 4, 4, 0)])
        failed = record(passes=[ran("second-audit", None, None, None, "failed")])
        changed = record(passes=[ran("second-audit", 1, 1, 1)])
        row = self.summary(quiet, failed, changed)["passes"][0]
        self.assertEqual((2, 1, 5, 1, 1, 0), tuple(row[k] for k in ("ok", "failed", "received", "changed", "contributed", "gaps")))

    def gaps(self, *found, **kw):
        out = self.summary(record(*found, passes=[ran("cold-read", **kw)]))
        return out["no_finder"], out["passes"][0]["gaps"], out["passes"][0]["uncounted"]

    def test_gaps_are_runs_whose_effect_is_unknown(self):
        self.assertEqual((0, 1, 0), self.gaps(changed=None))
        self.assertEqual((0, 1, 0), self.gaps(status="incomplete"))
        self.assertEqual((0, 0, 1), self.gaps(received=None))
        self.assertEqual((1, 1, 0), self.gaps(finding(passes={}), changed=1))
        self.assertEqual((1, 0, 0), self.gaps(finding(passes={}), changed=0), "it is known not to be this pass")
        self.assertEqual((1, 0, 0), self.gaps(finding(passes={"cold-read": "duplicate"}), changed=0))
        self.assertEqual((0, 0, 0), self.gaps(finding(passes={"cold-read": "found"}), changed=1))

    def test_tiers_stay_apart(self):
        out = self.summary(record(), record(tier="delta"))
        self.assertEqual({"full", "delta"}, {r["tier"] for r in out["passes"]})


class PendingTests(unittest.TestCase):
    def note(self, nid, body, who="other", day="2026-10-05"):
        return {"id": nid, "body": body, "created_at": day + "T00:00:00Z", "author": {"username": who}}

    def rows(self, records, notes, mr=None, limit=10):
        def fetch(base):
            if isinstance(notes, Exception):
                raise notes
            return notes if "/issues/" in base else []
        with patch.object(findings.contrib, "_notes", fetch), \
             patch.object(findings.contrib, "_get", lambda path: mr or {"state": "opened", "sha": "a" * 40}):
            return findings.pending(records, limit, "me")

    def test_only_later_notes_by_others(self):
        notes = [self.note(499, "before"), self.note(501, "mine", "me"), self.note(502, "bot", "drupalbot"),
                 self.note(503, "x" * 300 + "\n**Note 1:** done\x1b[31m in abc" + "y" * 300)]
        rows, left = self.rows([(IID, record(finding("r1-N1", severity="note")))], notes)
        found = [r for r in rows if r[0] == "note"]
        self.assertEqual(["503"], [r[2] for r in found])
        self.assertIn("Note 1:** done", found[0][4])
        self.assertNotIn("\x1b", found[0][4])
        self.assertLessEqual(len(found[0][4]), 240)
        self.assertEqual(0, left)

    def test_checked_date_limits_the_next_run(self):
        r = record(finding(checked="2026-10-06"))
        rows, _ = self.rows([(IID, r)], [self.note(501, "old"), self.note(502, "new", day="2026-10-06")])
        self.assertEqual(["502"], [x[2] for x in rows if x[0] == "note"])

    def test_silent_change_and_failed_fetch_are_reported(self):
        rows, _ = self.rows([(IID, record(finding()))], [], {"state": "merged", "sha": "b" * 40})
        self.assertIn(("mr", "ai!71001", "merged", "moved", "b" * 12), rows)
        rows, _ = self.rows([(IID, record(finding()))], RuntimeError("PRIVATE"))
        self.assertEqual(2, sum(r[0] == "missing" for r in rows))
        self.assertNotIn("PRIVATE", repr(rows))

    def test_settled_and_unposted_are_skipped_and_the_limit_is_reported(self):
        settled = record(finding(state="declined", evidence=[501], checked="2026-10-09"), finding("r1-F2", notes=[]))
        self.assertEqual(([], 0), self.rows([(IID, settled)], []))
        newer = record(finding(), posted="2026-10-20")
        newer["issue"] = "ai#9100002"
        both = [("9100002", newer), (IID, record(finding()))]
        for order in (both, both[::-1]):
            rows, left = self.rows(order, [], limit=1)
            self.assertEqual((["ai#" + IID], 1), ([r[1] for r in rows if r[0] == "issue"], left))


class CommandAndCommitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "contributions/issues" / IID / "findings.json"
        self.file.parent.mkdir(parents=True)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", CONTRIB_DATA_DIR=str(self.root))
        for name in ("GIT_INDEX_FILE", "EVAL_DDEV_DIR"):
            self.env.pop(name, None)

    def test_commands(self):
        with patch.object(findings.contrib, "CONTRIB", self.root / "contributions"):
            for args, r, code, text in ((["check"], None, 0, "0 valid"), (["summary"], None, 0, "0 findings posted"),
                                        (["pending"], None, 0, "0 issues shown"),
                                        (["check", IID], record(finding()), 0, "1 valid, 0 invalid"),
                                        (["check"], record(finding(severity="x")), 1, "findings[0].severity"),
                                        (["summary"], record(finding(severity="x")), 1, "1 invalid files"),
                                        (["check", "9100009"], None, 1, "no regular findings.json")):
                if r:
                    self.file.write_text(json.dumps(r))
                out = io.StringIO()
                with patch.object(sys, "argv", ["findings.py"] + args), contextlib.redirect_stdout(out):
                    self.assertEqual(code, findings.main())
                self.assertIn(text, out.getvalue())

    def test_linked_file_is_not_read(self):
        target = self.root / "elsewhere.json"
        target.write_text(json.dumps(record(finding())))
        self.file.symlink_to(target)
        with patch.object(findings.contrib, "CONTRIB", self.root / "contributions"):
            self.assertEqual(([], [(IID, "no regular findings.json")]), findings.load())

    def test_commit_check_reads_the_index(self):
        git = lambda *a: subprocess.run(("git",) + a, cwd=self.root, env=self.env, capture_output=True, text=True)
        check = lambda: subprocess.run((sys.executable, "-I", str(self.root / "check.py")), cwd=self.root, env=self.env,
                                       capture_output=True, text=True)
        shutil.copyfile(policy.__file__, self.root / "check.py")
        git("init", "-q")
        bad = copy.deepcopy(record(finding()))
        bad["findings"][0]["quote"] = "PRIVATE"
        self.file.write_text(json.dumps(bad))
        git("add", "contributions")
        self.file.write_text(json.dumps(record(finding())))
        r = check()
        self.assertEqual(1, r.returncode)
        self.assertNotIn("PRIVATE", r.stdout + r.stderr)
        git("add", "contributions")
        self.assertEqual(0, check().returncode, check().stderr)
        self.file.chmod(0o755)
        git("add", "contributions")
        self.assertEqual(1, check().returncode)

    def test_only_one_location(self):
        data = json.dumps(record(finding())).encode()
        for path, ok in (("contributions/issues/%s/findings.json" % IID, True),
                         ("contributions/issues/9100002/findings.json", False),
                         ("contributions/issues/%s/scripts/findings.json" % IID, False),
                         ("contributions/issues/%s/Findings.json" % IID, False),
                         ("contributions/reviews/%s/findings.json" % IID, False)):
            self.assertEqual(ok, policy.allowed(path, "100644", lambda: data), path)
        self.assertFalse(policy.allowed("contributions/issues/%s/findings.json" % IID, "120000", lambda: data))


if __name__ == "__main__":
    unittest.main()
