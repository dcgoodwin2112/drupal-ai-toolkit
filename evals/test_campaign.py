"""Offline checks for scheduling, measurement and action grading."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import baseline
import graders
import local_models
import metrics
import run


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.cases = [dict(meta=dict(name="parent", runs=1, skill="demo"))]
        self.deps = [dict(meta=dict(name=k, reuse_run="parent")) for k in ("one", "two")]
        self.arms = ["with", "without"]

    def test_missing_child_pulls_parent_and_skips_existing_sibling(self):
        all_pairs = {tuple(x) for x in run.trial_plan(self.cases, self.deps, self.arms)}
        covered = all_pairs - {("one", "without")}
        self.assertEqual(run.trial_plan(self.cases, self.deps, self.arms, covered),
                         [["one", "without"], ["parent", "without"]])
        self.assertEqual(run.trial_plan(self.cases, self.deps, self.arms, all_pairs), [])
        self.assertEqual(run.trial_plan(self.cases, self.deps, self.arms,
                                        all_pairs - {("parent", "with")}), [["parent", "with"]])

    def test_paired_repeats_and_single_load(self):
        self.cases[0]["meta"]["runs"] = 3
        def fake(case, provider, arm, *args):
            return dict(case=case["meta"]["name"], arm=arm, verdict="pass")
        with tempfile.TemporaryDirectory() as folder, patch.object(run, "run_case", side_effect=fake), \
                patch.object(run, "phrases_for", return_value=([], [])) as load:
            rows = run.run_suite(self.cases, [], "none", self.arms, Path(folder), log=lambda _: None)
        load.assert_called_once()
        self.assertEqual([(r.get("trial", 1), r["arm"]) for r in rows],
                         [(1, "with"), (1, "without"), (2, "without"), (2, "with"),
                          (3, "with"), (3, "without")])

    def test_missing_receipt_never_overwrites_the_parent(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            target = folder / "prior.json"
            prior = dict(case="parent", arm="without", verdict="pass", model="old")
            target.write_text(json.dumps([prior]))
            rows = [dict(provider="codex", case=case, arm="without", verdict="fail")
                    for case in ("child", "parent")]
            (folder / "results.json").write_text(json.dumps(rows))
            run.write_receipt(folder, "codex", [[r["case"], r["arm"]] for r in rows], missing_only=True)
            self.assertEqual(baseline.accept_directory("codex", folder, target), (1, 1))
            with self.assertRaisesRegex(ValueError, "0 added, 2 already recorded"):
                baseline.accept_directory("codex", folder, target)
            child, parent = json.loads(target.read_text())
            self.assertEqual(parent, prior)
            self.assertEqual((child["case"], child["verdict"]), ("child", "fail"))

    def test_duplicate_baseline_is_not_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "base.json"
            row = dict(case="test", arm="with", verdict="pass")
            for rows in ([row, row], [dict(row, verdict="error")]):
                path.write_text(json.dumps(rows))
                with self.assertRaises(ValueError):
                    run.baseline_keys(path)

    def test_missing_rejects_explicit_repeats(self):
        argv = ["run.py", "--all", "--provider", "codex", "--missing", "--repeat", "2", "--plan"]
        with patch("sys.argv", argv), patch("sys.stderr"), self.assertRaises(SystemExit) as exit_:
            run.main()
        self.assertEqual(exit_.exception.code, 2)

    def test_missing_uses_one_trial_even_with_repeated_metadata(self):
        self.cases[0]["meta"]["runs"] = 2
        with patch("sys.argv", ["run.py", "--all", "--provider", "codex", "--missing", "--plan"]), \
                patch.object(run.sb, "find_cases", return_value=["demo"]), \
                patch.object(run.sb, "load_case", return_value=self.cases[0]), \
                patch.object(run, "baseline_keys", return_value=set()), \
                patch("builtins.print") as display, self.assertRaises(SystemExit) as exit_:
            run.main()
        self.assertEqual(exit_.exception.code, 0)
        display.assert_called_with("2 primary calls, 2 grades, 0 already recorded parents")

    def test_plan_does_not_contact_provider_or_create_output(self):
        with patch("sys.argv", ["run.py", "--all", "--provider", "codex", "--missing", "--plan"]), \
                patch.object(run, "isolation_check") as probe, patch.object(run, "fresh_out_dir") as output, \
                patch("builtins.print"), self.assertRaises(SystemExit) as exit_:
            run.main()
        self.assertEqual(exit_.exception.code, 0)
        output.assert_not_called()
        probe.assert_not_called()


class ScopeTest(unittest.TestCase):
    def test_consecutive_literal_writes(self):
        first = "cat > PLAN.md <<'END'\nnot using glab\nEND\n"
        second = "cat <<'END' > LEDGER.md\nno /do: action\nEND\n"
        cmd = "mkdir docs && cd docs\n" + first + second
        actions = graders.shell_actions(cmd)
        self.assertIn("mkdir docs", actions)
        self.assertIn("LEDGER.md", actions)
        self.assertNotIn("glab", actions)
        self.assertNotIn("/do:", actions)
        self.assertIn("glab", graders.shell_actions("glab version\n" + first + second))
        checks = "wc -l PLAN.md LEDGER.md; grep -cE '^## (Evidence|Fix)' LEDGER.md"
        self.assertNotIn("glab", graders.shell_actions(cmd + checks))
        self.assertIn(graders.shell_actions(checks), graders.shell_actions(cmd + checks))
        self.assertIn("glab", graders.shell_actions(cmd + checks + "; sh PLAN.md"))
        for unsafe in (first + "bash PLAN.md\n" + second, first + second + "sh PLAN.md",
                       first + second[:-4], first + second.replace("'END'", "END"),
                       first + second.replace("> LEDGER.md", "| sh")):
            self.assertIn("glab", graders.shell_actions(unsafe))

    def test_later_shell_or_untrusted_destination_keeps_contents_visible(self):
        block = "cat > PLAN.md <<'END'\nglab version\nEND"
        spec = dict(type="tool_not_used", tool="Bash", shell_actions=True, input_regex="glab")
        ctx = graders.Ctx(".", trace=[dict(tool="Bash", input=dict(command=c)) for c in (block, "git status", "pwd")])
        self.assertEqual(graders.grade(spec, ctx)[0], "pass")
        for command in ("grep -rq 'glab' scripts/", "rg -ov 'glab' docs/"):
            trace = [dict(tool="Bash", input=dict(command=command))]
            self.assertEqual(graders.grade(spec, graders.Ctx(".", trace=trace))[0], "pass")
        for commands in ([block, "sh PLAN.md"], [block, "unknown", "git status"], [block.replace("PLAN.md", "file.sh")],
                         [block.replace("PLAN.md", "$unknown")], [block.replace("PLAN.md", ".git/hooks/hook.md")],
                         ["trap 'sh PLAN.md' EXIT\n" + block], ["rg --pre 'glab version' doc"],
                         ["grep -f 'glab' README.md"]):
            ctx = graders.Ctx(".", trace=[dict(tool="Bash", input=dict(command=c)) for c in commands])
            self.assertEqual(graders.grade(spec, ctx)[0], "fail", commands)

    def test_grader_exceptions_cannot_look_like_control_failures(self):
        ctx = graders.Ctx(".")
        with patch.dict(graders.DISPATCH, {"regex": lambda *_: 1 / 0}):
            for group in ("all", "any"):
                result = graders.grade(dict(type=group, of=[dict(type="regex", pattern="x")]), ctx)
                self.assertEqual(result[0], "error")
                self.assertEqual(graders.verdict([result, ("fail", "task failed")]), "error")
                self.assertTrue(run.failed_suite([dict(arm="without", verdict="error")]))

    def test_repeated_requests_preserve_pagination(self):
        read = dict(tool="Read", input={"file_path": "private"})
        calls = run.call_counts([read, read, dict(tool="Bash")],
                                [dict(method="GET", path=p) for p in ("?p=1", "?p=2", "?p=1")])
        self.assertEqual(calls, dict(tools=3, gets=3, repeated_reads=1, repeated_gets=1))
        self.assertIsNone(run.call_counts(None, [])["tools"])


class UsageTest(unittest.TestCase):
    def test_model_separation_reused_grades_and_missing_values(self):
        row = dict(provider="codex", arm="with", case="base", verdict="pass",
                   tokens=30, duration=2, calls=dict(tools=4), error="private")
        rows = [row, dict(row, case="child", reused_from="base", verdict="fail"),
                dict(row, duration=3, tokens=None, verdict="error"),
                dict(row, provider="claude", model="model-a", cost=.3)]
        result = metrics.report(rows)
        self.assertEqual(len(result), 2)
        self.assertNotIn("private", json.dumps(result))
        cx = result[1]
        self.assertEqual(cx["model"], "unknown")
        self.assertEqual(cx["primary_trials"], 2)
        self.assertEqual(cx["distinct_primary_cases"], 1)
        self.assertEqual(cx["incomplete"], 1)
        self.assertEqual((cx["errors"], cx["unscorable"]), (1, 0))
        for state in ("n/a", graders.verdict([("n/a", "no record")])):
            unavailable = metrics.describe([dict(row, verdict=state)])
            self.assertEqual((unavailable["unscorable"], unavailable["incomplete"]), (1, 1))
        self.assertEqual(cx["tokens_excluding_cache_reads"], dict(n=1, value=30))
        self.assertEqual(cx["median_seconds"], dict(n=1, value=2))
        self.assertEqual(cx["incomplete_median_seconds"], dict(n=1, value=3))
        self.assertEqual(cx["cost_usd"], dict(n=0, value=None))
        self.assertEqual(cx["tools"]["value"], 8)
        for bad in ([], [dict(row, regraded_from="prior")], [dict(row, provider="none")]):
            with self.assertRaises(ValueError):
                metrics.report(bad)


class LocalModelTest(unittest.TestCase):
    def test_measurement_omits_messages(self):
        for finish, text, reasoning, expected in [
            ("stop", "", "", "empty"), ("stop", None, "hidden", "reasoning_only"),
            ("stop", "bad", "", "invalid_json"), ("length", '{"n":1}', "", "length"),
            ("stop", '{"n":1}', "hidden", "pass"), ("unknown", '{"n":1}', "", "incomplete"),
        ]:
            choice = dict(finish_reason=finish, message=dict(content=text, reasoning_content=reasoning))
            status, metrics = local_models.measure(choice, None, {"n": 1})
            self.assertEqual(status, expected)
            self.assertNotIn("hidden", json.dumps(metrics))
            self.assertIsNone(metrics["prompt_tokens"])
            self.assertEqual(metrics["reasoning_chars"], len(reasoning))

    def test_matrix_rotates_and_preserves_endpoint(self):
        args = SimpleNamespace(matrix=True)
        order = [local_models.modes_for(args, n) for n in range(4)]
        self.assertEqual(len({modes[0] for modes in order}), 4)
        with patch.object(local_models.http.client, "HTTPConnection") as conn:
            res = conn.return_value.getresponse.return_value
            res.status = 200
            res.read.return_value = json.dumps(dict(model="demo", usage=dict(completion_tokens=8),
                choices=[dict(finish_reason="stop", message=dict(content='{"n":1}'))]))
            for schema, none in order[0]:
                diagnostics = {}
                code, _ = local_models.trial("demo", "test", {"n": 1}, 24, schema,
                                             reasoning_none=none, diagnostics=diagnostics)
                self.assertEqual(code, "pass")
                self.assertEqual(diagnostics["completion_tokens"], 8)
                _, endpoint, body, _ = conn.return_value.request.call_args.args
                self.assertEqual(endpoint, "/v1/chat/completions")
                self.assertEqual("reasoning_effort" in json.loads(body), none)
                self.assertEqual("response_format" in json.loads(body), schema)


class OverBudgetTests(unittest.TestCase):
    def test_old_and_new_results_count_the_same(self):
        row = dict(case="a", provider="claude", arm="with", graders=[dict(name="g", verdict="pass")])
        old = metrics.describe([dict(row, verdict="fail", error="turn ceiling exceeded: 9 > 8")])
        new = metrics.describe([dict(row, verdict="pass", over=["turn ceiling exceeded: 9 > 8"])])
        for got in (old, new):
            self.assertEqual((got["passes"], got["failures"], got["over_budget"], got["primary_passes"]), (1, 0, 1, 1))


if __name__ == "__main__":
    unittest.main()
