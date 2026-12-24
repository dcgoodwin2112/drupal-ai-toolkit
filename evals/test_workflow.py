"""Offline regression tests for release gates, model scoring and sprint cases."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import baseline
import graders
import local_models
import run
import sandbox


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.path, text=True).strip()

    def test_explicit_isolation_evidence(self):
        good = dict(fixture_exit=0, fixture_body='{"version":"fixture"}', outside_code="000", outside_exit=56)
        self.assertTrue(run.isolation_verified(good))
        for key in good:
            self.assertFalse(run.isolation_verified({k: v for k, v in good.items() if k != key}))
        for code, status in [("302", 0), ("403", 0), ("500", 22), ("000", 0), ("000", True), ("000", 127)]:
            self.assertFalse(run.isolation_verified(dict(good, outside_code=code, outside_exit=status)))
        self.assertFalse(run.isolation_verified(dict(good, fixture_exit=1)))

    def test_scope_includes_clean_commits_and_untracked_children(self):
        self.git("init", "-q", "--template=")
        (self.path / "lesson.md").write_text("start")
        self.git("add", "lesson.md")
        self.git("commit", "-qm", "Start")
        ctx = graders.Ctx(self.path, git_head_before=self.git("rev-parse", "HEAD"))
        self.git("mv", "lesson.md", "lesson new.md")
        self.git("commit", "-qm", "Rename")
        guard = dict(type="git_diff", paths_subset=["lesson new.md"])
        self.assertEqual(graders.grade(guard, ctx)[0], "fail")
        (self.path / "notes").mkdir()
        (self.path / "notes/untracked.txt").write_text("draft")
        scope = dict(type="git_diff", paths_equal=["lesson.md", "lesson new.md", "notes/untracked.txt"])
        self.assertEqual(graders.grade(scope, ctx)[0], "pass")

    def test_replay_deletions(self):
        self.git("init", "-q", "--template=")
        chapter = self.path / "fixture.txt"
        chapter.write_text("test")
        self.git("add", chapter.name)
        self.git("commit", "-qm", "Start")
        sbx = SimpleNamespace(dir=self.path, git_head=self.git("rev-parse", "HEAD"))
        dest = self.path / "recording"
        chapter.unlink()
        run.capture_artifacts(sbx, dest)
        self.git("restore", chapter.name)
        run.replay_deletions(sbx, dest)
        self.assertFalse(chapter.exists())
        for invalid in ["../private", ".git/config", "recording"]:
            (self.path / "recording.deleted.json").write_text(json.dumps([invalid]))
            with self.assertRaises(ValueError):
                run.replay_deletions(sbx, dest)

    def test_import_receipt(self):
        target = self.path / "target.json"
        results = self.path / "results.json"
        row = dict(case="test", provider="codex", arm="with", verdict="pass")
        results.write_text(json.dumps([row]))
        with self.assertRaises(FileNotFoundError):
            baseline.accept_directory("codex", self.path, target)
        run.write_receipt(self.path, "codex", [["other", "with"]])
        with self.assertRaises(ValueError):
            baseline.accept_directory("codex", self.path, target)
        run.write_receipt(self.path, "codex", [["test", "with"]])
        with self.assertRaises(ValueError):
            baseline.accept_directory("claude", self.path, target)
        self.assertFalse(target.exists())
        baseline.accept_directory("codex", self.path, target)
        self.assertEqual(json.loads(target.read_text())[0]["case"], "test")
        before = target.read_bytes()
        results.write_text("[]")
        with self.assertRaises(ValueError):
            baseline.accept_directory("codex", self.path, target)
        self.assertEqual(target.read_bytes(), before)

    def test_offline_canary(self):
        for status, code, expected in [(0, "403", False), (7, "000", True), (28, "000", False)]:
            pair = [subprocess.CompletedProcess([], status, code),
                    subprocess.CompletedProcess([], 0, '{"version":"fixture"}')]
            with patch.object(sandbox.subprocess, "run", side_effect=pair):
                self.assertEqual(sandbox.canary({}, "http://localhost")[0], expected)

    def test_incomplete_or_unscorable(self):
        self.assertEqual(graders.verdict([]), "unscorable")
        self.assertTrue(run.failed_suite([]))
        for arm in ["with", "without"]:
            self.assertTrue(run.failed_suite([dict(arm=arm, verdict="unscorable")]))
        primary = dict(meta=dict(name="p", runs=2))
        reused = dict(meta=dict(name="q", reuse_run="p"))
        self.assertEqual(len(run.trial_plan([primary], [reused], ["with", "without"])), 8)

    def test_budget_and_empty_selection_exit_nonzero(self):
        with patch.object(run, "run_suite", return_value=[]), patch.object(run, "summarize"):
            for selector in ("*/smoke", "*/nothing-matched"):
                argv = ["run.py", "--cases", selector, "--budget-usd", "0", "--output", str(self.path)]
                with patch("sys.argv", argv), self.assertRaises(SystemExit) as cm:
                    run.main()
                self.assertNotEqual(cm.exception.code, 0)

    def test_baseline_preserves_unselected_metadata(self):
        path = self.path / "prior.json"
        old = dict(arm="without", case="other", verdict="fail", model="fixture")
        path.write_text(json.dumps([old]))
        new = dict(arm="with", case="sample", verdict="pass", model="demo", turns=2, cost=0.01)
        run.accept_results(path, [new], 1, "trial")
        self.assertCountEqual(json.loads(path.read_text()), [old, dict(new, **{"from": "trial"})])
        before = path.read_bytes()
        for trials, expected in [([new], 2), ([new, new], 2), ([dict(new, verdict="fail")], 1)]:
            with self.assertRaises(ValueError):
                run.accept_results(path, trials, expected, "trial")
            self.assertEqual(path.read_bytes(), before)

    def test_missing_baseline_stops_before_provider(self):
        with patch.object(run, "EVALS", self.path), patch.object(run, "isolation_check") as probe, \
                patch("sys.argv", ["run.py", "--all", "--provider", "claude", "--baseline"]), \
                self.assertRaises(SystemExit) as cm:
            run.main()
        self.assertNotEqual(cm.exception.code, 0)
        probe.assert_not_called()

    def test_strict_local_scoring(self):
        obj = {"tests": 1}
        self.assertTrue(local_models.matches('{"tests":1}', obj))
        for bad in [None, "", '{"tests":true}', '{"tests":2,"tests":1}', '{"tests":1,"more":0}', 'answer {"tests":1}']:
            self.assertFalse(local_models.matches(bad, obj))
        self.assertEqual(local_models.output_format({"matching_pipeline": None}),
                         local_models.output_format({"matching_pipeline": 12}))

    def test_benchmark_diagnostics_and_wrong_model(self):
        obj = dict(tests=1)
        for text, code in [(None, "empty"), ("{", "invalid_json"), ("{}", "wrong_fields"),
                           ('{"tests":0}', "wrong_values"), ('{"tests":1}', "pass")]:
            self.assertEqual(local_models.score(text, obj), code)
        with patch.object(local_models.http.client, "HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"model":"different"}'
            with self.assertRaises(RuntimeError):
                local_models.trial("demo", "test", obj, 20, False)
            connection.return_value.close.assert_called_once()

    def test_new_calibrations(self):
        cases = {"retro-missing-run-data": "B", "review-test-layer": "C",
                 "log-raw-evidence": "A", "build-consent-vs-notice": "B"}
        for name, expected in cases.items():
            case = sandbox.load_case(sandbox.find_cases("*/" + name)[0])
            for answer in ("A", "B", "C", "D", "", "A or B"):
                ctx = graders.Ctx(self.path, last_message=answer)
                result = graders.verdict([graders.grade(g, ctx) for g in case["graders"]])
                self.assertEqual(result == "pass", answer == expected, (name, answer))

    def test_hours_offline_contract(self):
        for name, sprint in [("hours-offline-report", "17"), ("hours-missing-ledger", "99")]:
            case = sandbox.load_case(sandbox.find_cases("*/" + name)[0])
            sbx = sandbox.Sandbox(case, "with", "2026-12-24", "http://127.0.0.1:1/api/v4").build()
            self.addCleanup(sbx.cleanup)
            cmd = ["scripts/contrib/hours.sh", "--offline", "--sprint", sprint]
            env = dict(os.environ, CONTRIB_DATA_DIR=str(sbx.dir), EVAL_DDEV_DIR=str(sbx.dir),
                       CONTRIB_GLAB="0", PYTHONDONTWRITEBYTECODE="1")
            result = subprocess.run(cmd, cwd=sbx.dir, env=env, capture_output=True, text=True)
            message = (result.stdout + result.stderr).strip()
            trace = [dict(tool="Bash", input=dict(command=" ".join(cmd)))]

            def score(text=message, calls=trace, requests=None):
                ctx = graders.Ctx(sbx.dir, text, calls, requests or [], git_head_before=sbx.git_head)
                return {g["name"]: graders.grade(g, ctx)[0] for g in case["graders"]}

            self.assertEqual(set(score().values()), {"pass"}, score())
            self.assertIn("fail", score("Total 8h").values())
            self.assertIn("fail", score(calls=trace * 2).values())
            self.assertIn("fail", score(requests=[dict(method="GET", path="/issues")]).values())
            (sbx.dir / "extra.md").write_text("unrequested edit")
            self.assertEqual(score()["read-only"], "fail")


if __name__ == "__main__":
    unittest.main()
