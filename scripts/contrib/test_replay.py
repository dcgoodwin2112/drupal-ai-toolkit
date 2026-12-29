#!/usr/bin/env python3
"""Offline tests for replay.py. Run: python3 scripts/contrib/test_replay.py"""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay  # noqa: E402

CASE = {"schema": 1, "mr": "example!7", "tier": "small", "title": "Synthetic change", "base": "a" * 40, "head": "b" * 40,
        "truth": [{"id": "F1", "severity": "should-fix", "files": ["src/A.php"], "claim": "Drops the last row.", "basis": "fixed"},
                  {"id": "N1", "severity": "note", "files": ["README.md"], "claim": "Old name.", "basis": "fixed"}],
        "false": [{"id": "X1", "claim": "Leaks a handle.", "basis": "the caller closes it"}]}
CLEAN = dict(CASE, truth=[], false=[])


def rec(matches, severity="should", case=CASE, **kw):
    return dict({"status": "ok", "truth": replay.digest(case), "matches": matches, "cost": 1.0, "seconds": 120,
                 "candidates": [{"id": c, "severity": severity} for c in matches]}, **kw)


class ReplayTests(unittest.TestCase):
    def test_case_validation(self):
        self.assertEqual(replay.problems(CASE), [])
        for change in ({"tier": "huge"}, {"head": "abc"}, {"mr": "example#7"}, {"title": " "}, {"extra": 1},
                       {"truth": [dict(CASE["truth"][0], severity="big")]}, {"truth": CASE["truth"] + CASE["truth"][:1]},
                       {"false": [{"id": "X1", "claim": "x"}]}, {"false": [dict(CASE["false"][0], id="F9")]}):
            self.assertTrue(replay.problems(dict(CASE, **change)), change)

    def test_tally_separates_major_notes_false_and_unchecked(self):
        cases = {"1": CASE, "2": CLEAN}
        got = replay.tally([("1", rec({"C1": "F1", "C2": "F1", "C3": "X1", "C4": "new"})), ("2", rec({"C1": "new"}, "nit", CLEAN))], cases)
        self.assertEqual({k: got[k] for k in ("major", "major_found", "notes", "notes_found", "false", "new", "clean", "clean_alarms")},
                         dict(major=1, major_found=1, notes=1, notes_found=0, false=1, new=1, clean=1, clean_alarms=0))
        self.assertEqual(replay.tally([("2", rec({"C1": "new"}, "must", CLEAN))], cases)["clean_alarms"], 1)

    def test_judge_reply_must_cover_every_candidate_once(self):
        two = [{"id": "C1"}, {"id": "C2"}]
        reply = lambda rows: "```json\n%s\n```" % json.dumps({"matches": [{"candidate": c, "id": i} for c, i in rows]})
        self.assertEqual(replay.parse_matches(reply([("C1", "F1"), ("C2", "new")]), CASE, two), {"C1": "F1", "C2": "new"})
        for rows in ([("C1", "F1")], [("C1", "F9"), ("C2", "new")], [("C1", "F1"), ("C1", "new"), ("C2", "new")]):
            self.assertIsNone(replay.parse_matches(reply(rows), CASE, two))
        self.assertIsNone(replay.parse_matches("none", CASE, two))

    def test_judge_does_not_see_model_severity_or_basis(self):
        text = replay.judge_prompt(CASE, [{"id": "C1", "file": "a", "line": 1, "title": "t", "claim": "c", "severity": "must", "model": "m-1"}])
        for hidden in ("m-1", '"must"', "should-fix", "the caller closes it"):
            self.assertNotIn(hidden, text)

    def test_reference_leaves_out_only_the_module_under_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "ref"
            for d in ("core/lib", "modules/example/src", "modules/other/example"):
                (ref / d).mkdir(parents=True)
                (ref / d / "f.php").write_text("x")
            out = replay.reference_without("example", ref, Path(tmp) / "out")
            self.assertEqual(sorted(str(p.relative_to(out)) for p in out.rglob("f.php")), ["core/lib/f.php", "modules/other/example/f.php"])

    def test_repository_fetches_and_requires_the_merge_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            git = lambda *a: subprocess.run(["git", "-C", str(src), "-c", "user.name=T", "-c", "user.email=t@example.com", *a],
                                            check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            git("config", "uploadpack.allowAnySHA1InWant", "true")
            shas = []
            for n in range(3):
                (src / "f").write_text(str(n)); git("add", "."); git("commit", "-qm", str(n)); shas.append(git("rev-parse", "HEAD"))
            case = dict(CASE, base=shas[0], head=shas[2])
            repo = replay.repository(case, Path(tmp) / "cache", str(src))
            self.assertEqual(repo.name, "example.git")
            with self.assertRaisesRegex(ValueError, "merge base"):
                replay.repository(dict(CASE, base=shas[2], head=shas[0]), Path(tmp) / "cache", str(src))

    def test_table_compares_shared_cases_and_skips_stale_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for iid, case in (("1", CASE), ("2", CLEAN)):
                (root / "issues" / iid).mkdir(parents=True)
                (root / "issues" / iid / replay.NAME).write_text(json.dumps(case))
            runs = root / "runs/replay"
            replay.write(runs / "m-a@high/1-1.json", rec({"C1": "F1"}))
            replay.write(runs / "m-a@high/2-1.json", rec({}, case=CLEAN))
            replay.write(runs / "m-b@low/1-1.json", rec({"C1": "new"}))
            replay.write(runs / "m-b@low/2-1.json", rec({}, truth="old"))
            out = io.StringIO()
            with patch.object(replay, "RUNS", runs), patch.object(replay.contrib, "CONTRIB", root), contextlib.redirect_stdout(out):
                self.assertEqual(replay.main(["table"]), 0)
            self.assertIn("1 of 2 cases", out.getvalue())
            self.assertRegex(out.getvalue(), r"m-a@high\tall\t1\t1/1\t0/1")
            self.assertRegex(out.getvalue(), r"m-b@low\tall\t1\t0/1\t0/1\t0\t1")

    def test_no_model_calls_inside_an_eval(self):
        with patch.dict(os.environ, EVAL_DDEV_DIR="/x"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(replay.main(["run", "--model", "m", "--effort", "low"]), 3)
            self.assertEqual(replay.main(["score"]), 3)


if __name__ == "__main__":
    unittest.main()
