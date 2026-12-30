#!/usr/bin/env python3
"""Runner-level tests: Claude model pinning, tag filter, summary, suite budget and halt. Run: python3 evals/test_run.py"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import subprocess
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run as runner  # noqa: E402
import sandbox as sb  # noqa: E402

EVALS = Path(__file__).resolve().parent


def claude_line(kind, **kw):
    return json.dumps(dict({"type": kind}, **kw))


def assistant(model, parent=None, tool=None):
    content = [{"type": "tool_use", "name": tool, "input": {}}] if tool else [{"type": "text", "text": "x"}]
    return claude_line("assistant", message={"model": model, "content": content}, parent_tool_use_id=parent)


class ClaudeModelTests(unittest.TestCase):
    RESULT = claude_line("result", result="done", total_cost_usd=0.12, num_turns=3, usage={"output_tokens": 5},
                         modelUsage={"claude-haiku-5-5": {"costUSD": 0.11}, "claude-sonnet-5-5": {"costUSD": 0.01}})

    def setUp(self):
        self._settings, self._env = dict(runner.SETTINGS), os.environ.pop(runner.CLAUDE_MODEL_VAR, None)

    def tearDown(self):
        runner.SETTINGS.clear(); runner.SETTINGS.update(self._settings)
        os.environ.pop(runner.CLAUDE_MODEL_VAR, None)
        if self._env is not None:
            os.environ[runner.CLAUDE_MODEL_VAR] = self._env

    def test_served_model_is_recorded_without_a_pin(self):
        ev = runner.parse_claude_events("\n".join(["not json", assistant("claude-opus-5-5", tool="Read"), assistant("claude-opus-5-5"), self.RESULT]))
        self.assertEqual((ev["model"], ev["error"], ev["last"], ev["turns"], ev["cost"]), ("claude-opus-5-5", None, "done", 3, 0.12))
        self.assertEqual([c["tool"] for c in ev["trace"]], ["Read"])
        self.assertEqual(ev["model_usage"], {"claude-haiku-5-5": 0.11, "claude-sonnet-5-5": 0.01})

    def test_subagent_and_synthetic_messages_do_not_count_as_the_served_model(self):
        ev = runner.parse_claude_events("\n".join([assistant("claude-haiku-5-5"), assistant("claude-sonnet-5-5", parent="toolu_1"), assistant("<synthetic>"), self.RESULT]), "claude-haiku-5-5")
        self.assertEqual((ev["model"], ev["error"]), ("claude-haiku-5-5", None))

    def test_a_served_model_other_than_the_pin_is_an_error(self):
        ev = runner.parse_claude_events("\n".join([assistant("claude-haiku-5-5"), assistant("claude-opus-5-5"), assistant("claude-opus-5-5"), self.RESULT]), "claude-haiku-5-5")
        self.assertEqual(ev["model"], "claude-opus-5-5 x2,claude-haiku-5-5 x1")
        self.assertEqual(ev["error"], "served claude-opus-5-5, requested claude-haiku-5-5")

    def test_an_alias_or_an_undated_id_matches_the_served_id(self):
        for pin in ("haiku", "claude-haiku-5-5"):
            ev = runner.parse_claude_events("\n".join([assistant("claude-haiku-5-5-20261001"), self.RESULT]), pin)
            self.assertIsNone(ev["error"])

    def test_no_assistant_message_gives_no_model(self):
        self.assertIsNone(runner.parse_claude_events(self.RESULT, "haiku")["model"])

    def test_pin_precedence_flag_then_case_then_env(self):
        case = {"meta": {"claude_model": "from-case"}}
        os.environ[runner.CLAUDE_MODEL_VAR] = "from-env"
        runner.SETTINGS["claude_model"] = "from-flag"
        self.assertEqual(runner.claude_model_pin(case), "from-flag")
        runner.SETTINGS["claude_model"] = None
        self.assertEqual(runner.claude_model_pin(case), "from-case")
        self.assertEqual(runner.claude_model_pin({"meta": {}}), "from-env")
        del os.environ[runner.CLAUDE_MODEL_VAR]
        self.assertEqual(runner.claude_model_pin({"meta": {}}), "claude-opus-5-6")

    def test_command_carries_the_model_only_when_pinned(self):
        case = sb.load_case(sb.find_cases("*/smoke")[0])
        class Box: dir, today, api_url = Path("/tmp/x"), "2026-11-12", "http://127.0.0.1:1/api/v4"
        plain, pinned = runner.claude_command(case, Box, None), runner.claude_command(case, Box, "claude-haiku-5-5")
        self.assertNotIn("--model", plain)
        self.assertEqual(pinned[-2:], ["--model", "claude-haiku-5-5"])
        self.assertNotIn("--effort", plain)
        self.assertEqual(runner.claude_command(case, Box, None, "medium")[-2:], ["--effort", "medium"])

    def test_effort_defaults_to_the_level_live_sessions_pin(self):
        live = json.loads((runner.ROOT / ".claude/settings.json").read_text())["env"][runner.EFFORT_VAR]
        runner.SETTINGS["claude_effort"] = None
        self.assertEqual(runner.claude_effort(), live)
        runner.SETTINGS["claude_effort"] = "low"
        self.assertEqual(runner.claude_effort(), "low")

    def test_sprint_command_models_match_their_cases(self):
        """Each sprint command names one skill; the cases of that skill run on the command's model unless pinned to Haiku."""
        commands = sorted((runner.ROOT / ".claude/commands").glob("sprint-*.md"))
        self.assertEqual([c.stem for c in commands], ["sprint-hours", "sprint-log", "sprint-radar"])
        for command in commands:
            meta, body = sb.parse_md(command)
            skill = re.search(r"`(ai-[a-z-]+)` skill", body).group(1)
            pins = {sb.load_case(c)["meta"].get("claude_model") for c in sb.find_cases(skill + "/*")}
            self.assertEqual(pins - {"claude-haiku-5-5"}, {meta["model"]}, skill)


class TagFilterTests(unittest.TestCase):
    def test_quick_subset(self):
        cases = [sb.load_case(c) for c in sb.find_cases("*/*")]
        quick = sorted(c["meta"]["name"] for c in runner.filter_tags(cases, "quick"))
        self.assertEqual(quick, ["know-checkpoint-a", "radar-todo-shape", "review-small-tier-plan", "smoke"])
        self.assertEqual(runner.filter_tags(cases, "quick,knowledge"), [c for c in cases if c["meta"]["name"] == "know-checkpoint-a"])
        self.assertEqual(runner.filter_tags(cases, "nope"), [])


class SummaryTests(unittest.TestCase):
    def test_invalid_controls_are_not_signal(self):
        with tempfile.TemporaryDirectory() as tmp:
            recs = [dict(case="smoke", arm=a, verdict=v, provider="claude", skill="ai-contrib-log", graders=[])
                    for a, v in (("with", "pass"), ("without", "fail"))]
            self.assertFalse(runner.failed_suite(recs))
            for verdict in ("error", "contaminated"):
                recs[1]["verdict"] = verdict
                self.assertTrue(runner.failed_suite(recs))
                runner.summarize(recs, Path(tmp))
                report = (Path(tmp) / "summary.md").read_text()
                self.assertIn("incomplete comparison | smoke", report)
                self.assertNotIn("with-only (skill helps) | smoke", report)

    def test_calibration_cases_are_reported_apart_from_signal(self):
        out = Path(tempfile.mkdtemp())
        recs = [{"case": c, "skill": "x", "arm": a, "provider": "none", "verdict": "pass", "graders": [], "turns": 1, "cost": 0}
                for c in ("know-utc-rule", "know-checkpoint-a") for a in ("with", "without")]
        runner.summarize(recs, out)
        md = (out / "summary.md").read_text()
        self.assertRegex(md, r"both pass \(no signal\) \| know-checkpoint-a \|")
        self.assertRegex(md, r"calibration[^|]*\| know-utc-rule \|")
        shutil.rmtree(out)


class StoredAnswerTests(unittest.TestCase):
    def test_answers_must_exist_and_score_as_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "answers"
            folder.mkdir()
            case = {"dir": Path(tmp), "meta": {"name": "x"}, "graders": [{"type": "regex", "pattern": "yes"}]}
            (folder / "pass-1.md").write_text("yes\n")
            self.assertEqual(runner.answer_problems([case]), ["x: needs answers/pass-*.md and answers/fail-*.md"])
            (folder / "fail-1.md").write_text("yes, but wrong\n")
            self.assertEqual(runner.answer_problems([case]), ["x: fail-1.md scored pass"])
            (folder / "fail-1.md").write_text("no\n")
            self.assertEqual(runner.answer_problems([case]), [])

    def test_file_graders_need_no_stored_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = {"dir": Path(tmp), "meta": {"name": "x"}, "graders": [{"type": "regex", "target": "file:a.md", "pattern": "yes"}]}
            self.assertEqual(runner.answer_problems([case]), [])


class SuiteControlTests(unittest.TestCase):
    """A fake provider drives run_suite through real sandboxes (smoke scenario) without any model."""

    def setUp(self):
        self.calls = []
        self.out = Path(tempfile.mkdtemp())
        runner.PROVIDER_HOSTS["fake"] = []
        self.cases = [sb.load_case(sb.find_cases(n)[0]) for n in ("ai-contrib-log/smoke", "ai-contrib-log/know-utc-rule", "ai-contrib-build/know-checkpoint-a")]

    def tearDown(self):
        runner.PROVIDERS.pop("fake", None); runner.PROVIDER_HOSTS.pop("fake", None); shutil.rmtree(self.out)

    def _install(self, script):
        def fake(case, sbx, env, timeout):
            self.calls.append(case["meta"]["name"])
            r = script[len(self.calls) - 1]
            return {"last_message": r.get("msg", "ok"), "trace": [], "turns": 1, "cost": r.get("cost"), "error": r.get("error"), "duration": 0.0}
        runner.PROVIDERS["fake"] = fake

    def test_capture_error_does_not_abort_suite(self):
        self._install([{}, {}])
        with patch.object(runner, "capture_artifacts", side_effect=[subprocess.CalledProcessError(128, "git"), None]):
            recs = runner.run_suite(self.cases[:2], [], "fake", ["with"], self.out, log=lambda *_: None)
        self.assertEqual("capture", recs[0]["error_kind"])
        self.assertEqual("error", recs[0]["verdict"])
        self.assertEqual(2, len(recs))
        self.assertTrue((self.out / "smoke-with-trace.json").exists())

    def test_stops_at_first_provider_error(self):
        self._install([{"error": "claude exited 1: overloaded"}, {}, {}])
        logs = []
        recs = runner.run_suite(self.cases, [], "fake", ["with"], self.out, log=logs.append)
        self.assertEqual(self.calls, ["smoke"])
        self.assertEqual([r["verdict"] for r in recs], ["error"]); self.assertEqual(recs[0]["error_kind"], "provider")
        self.assertTrue(any("stopping the suite" in l for l in logs))

    def test_keep_going_runs_past_provider_errors(self):
        self._install([{"error": "boom"}, {}, {}])
        runner.run_suite(self.cases, [], "fake", ["with"], self.out, keep_going=True, log=lambda *a: None)
        self.assertEqual(len(self.calls), 3)

    def test_turn_ceiling_fails_the_suite_and_not_the_answer(self):
        def fake(case, sbx, env, timeout):
            return {"last_message": "2 unlogged contribution day(s) since 2026-08-24", "trace": [], "turns": 9, "cost": None, "error": None, "duration": 0.0}
        runner.PROVIDERS["fake"] = fake
        smoke = dict(self.cases[0], meta=dict(self.cases[0]["meta"], max_turns=8))
        r = runner.run_case(smoke, "fake", "with", self.out)
        self.assertEqual(r["verdict"], "pass"); self.assertIn("turn ceiling", r["over"][0])
        self.assertTrue(runner.failed_suite([r]))
        smoke["meta"]["max_turns"] = 9
        r = runner.run_case(smoke, "fake", "with", self.out)
        self.assertNotIn("over", r); self.assertFalse(runner.failed_suite([r]))

    def test_turn_ceiling_does_not_gate_the_control_arm(self):
        def fake(case, sbx, env, timeout):
            return {"last_message": "2 unlogged contribution day(s) since 2026-08-24", "trace": [], "turns": 40, "cost": None, "error": None, "duration": 0.0}
        runner.PROVIDERS["fake"] = fake
        smoke = dict(self.cases[0], meta=dict(self.cases[0]["meta"], max_turns=8))
        phrases, allowed = runner.phrases_for(smoke["meta"]["skill"])
        r = runner.run_case(smoke, "fake", "without", self.out, None, phrases, allowed)
        self.assertEqual(r["contamination"], [])
        self.assertIn("turn ceiling", r["over"][0]); self.assertEqual(runner.over_budget(r), [])
        self.assertFalse(runner.failed_suite([r]))
        r["over"].append("cost ceiling exceeded: $9.00")
        self.assertTrue(runner.failed_suite([r]))
        self.assertTrue(runner.failed_suite([dict(arm="without", verdict="fail", error="cost ceiling exceeded: $9.00")]))  # older results

    def test_budget_stops_before_the_case_that_would_exceed_it(self):
        self._install([{"cost": 0.4}, {"cost": 0.4}, {"cost": 0.4}])
        logs = []
        recs = runner.run_suite(self.cases, [], "fake", ["with"], self.out, budget_usd=0.8, log=logs.append)
        self.assertEqual(self.calls, ["smoke", "know-utc-rule"])
        self.assertTrue(any("budget reached" in l for l in logs))
        self.assertEqual(len(recs), 2)


class WorkspaceRecordTests(unittest.TestCase):
    def test_records_carry_the_sandbox_workspace_path(self):
        """runlog.py transcript <workspace> needs the path after the sandbox is gone."""
        import subprocess
        out = Path(tempfile.mkdtemp())
        r = subprocess.run([sys.executable, str(EVALS / "run.py"), "--cases", "ai-contrib-log/smoke", "--provider", "none", "--output", str(out)], capture_output=True, text=True, timeout=300)
        self.assertTrue((out / "results.json").exists(), r.stdout[-500:] + r.stderr[-500:])  # exit 1 is expected: no model, so the graders fail
        recs = json.loads((out / "results.json").read_text())
        self.assertTrue(recs)
        for rec in recs:
            self.assertTrue(rec.get("workspace"), rec)
            self.assertTrue(Path(rec["workspace"]).is_absolute())
            self.assertFalse(Path(rec["workspace"]).exists())  # cleaned up, which is why the path must be recorded
        shutil.rmtree(out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
