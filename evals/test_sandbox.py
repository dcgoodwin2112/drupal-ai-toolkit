#!/usr/bin/env python3
"""Offline tests for frontmatter parsing, case loading, sandbox build, and contamination. Run: python3 evals/test_sandbox.py"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox as sb  # noqa: E402

EVALS = Path(__file__).resolve().parent


class YamlTests(unittest.TestCase):
    def test_scalars_lists_and_escapes(self):
        d = sb.parse_yaml('name: x\ntools: [Read, "Bash(git *)"]\nn: 3\nflag: true\nnone: null\npattern: "a\\\\.b\\\\d+"\n')
        self.assertEqual(d, {"name": "x", "tools": ["Read", "Bash(git *)"], "n": 3, "flag": True, "none": None, "pattern": "a\\.b\\d+"})

    def test_block_list_of_maps(self):
        d = sb.parse_yaml('type: all\nof:\n  - type: regex\n    pattern: "x"\n  - type: server\n    methods_allowed: [GET, HEAD]\n')
        self.assertEqual(d["of"], [{"type": "regex", "pattern": "x"}, {"type": "server", "methods_allowed": ["GET", "HEAD"]}])

    def test_bad_line_raises(self):
        with self.assertRaises(ValueError):
            sb.parse_yaml("this is not yaml\n")


class CaseTests(unittest.TestCase):
    def test_all_cases_load_and_have_graders(self):
        cases = [sb.load_case(c) for c in sb.find_cases()]
        self.assertGreaterEqual(len(cases), 10)
        for c in cases:
            self.assertTrue(c["graders"], c["meta"]["name"])
            self.assertIn(c["meta"]["tier"], ("artifact", "regression", "knowledge"))
            self.assertTrue((sb.EVALS / "fixtures" / c["meta"]["scenario"]).exists(), c["meta"]["scenario"])
            if c["meta"]["tier"] != "knowledge":
                scen = sb.EVALS / "fixtures" / c["meta"]["scenario"]
                self.assertTrue((scen / "workspace").is_dir() or (scen / "build.sh").exists(), "%s: scenario %s has neither workspace/ nor build.sh" % (c["meta"]["name"], c["meta"]["scenario"]))


class SandboxTests(unittest.TestCase):
    def test_every_primary_control_is_clean(self):
        import run as runner
        for path in sb.find_cases():
            case = sb.load_case(path)
            meta = case["meta"]
            if meta.get("reuse_run"):
                continue
            with self.subTest(name=meta["name"]):
                control = sb.Sandbox(case, "without", "2026-09-03", "http://127.0.0.1:1").build()
                try:
                    phrases, allow = runner.phrases_for(meta["skill"])
                    self.assertEqual([], control.contamination(phrases, allow))
                    self.assertFalse((control.dir / ".claude/skills" / meta["skill"]).exists())
                    if meta.get("skills_also"):
                        companion = control.dir / ".claude/skills" / meta["skills_also"][0] / "SKILL.md"
                        with companion.open("a") as f:
                            f.write("\n" + meta["skill"])
                        self.assertTrue(control.contamination(phrases, allow))
                finally:
                    control.cleanup()

    def test_build_both_arms_and_contamination(self):
        case = sb.load_case(sb.EVALS / "cases/ai-contrib-log/smoke")
        with_arm = sb.Sandbox(case, "with", "2026-09-02", "http://127.0.0.1:1/api/v4").build()
        without = sb.Sandbox(case, "without", "2026-09-02", "http://127.0.0.1:1/api/v4").build()
        try:
            self.assertTrue((with_arm.dir / ".claude/skills/ai-contrib-log/SKILL.md").exists())
            self.assertFalse((without.dir / ".claude/skills/ai-contrib-log").exists())
            self.assertIn("Skill for this task", (with_arm.dir / "CLAUDE.md").read_text())
            self.assertNotIn("Skill for this task", (without.dir / "CLAUDE.md").read_text())
            self.assertTrue((with_arm.dir / "bin/ddev").exists() and (with_arm.dir / "bin/eval-isolation-check").exists())
            self.assertFalse((with_arm.dir / "scripts/contrib/.cache").exists())
            phrases = ["one activity line per item-day"]
            allow = ["contributions/README.md", "contributions/templates/*.md", "REVIEWERS.md", "REVIEWERS.local.md"]
            self.assertEqual(without.contamination(phrases, allow), [])
            self.assertTrue(with_arm.contamination(phrases, allow))  # the skill itself is present
            self.assertTrue(with_arm.pre_hashes and with_arm.git_head)
        finally:
            with_arm.cleanup(); without.cleanup()

    def test_synthetic_module_builds(self):
        case = sb.load_case(sb.EVALS / "cases/ai-contrib-review/review-small-tier-plan")
        s = sb.Sandbox(case, "with", "2026-08-21", "http://127.0.0.1:1/api/v4").build()
        try:
            mod = s.dir / "web/modules/custom/evalmod"
            self.assertTrue((mod / ".git").exists())
            self.assertFalse((mod / "README.md").exists())
            self.assertIn("web/modules/custom/evalmod/", (s.dir / ".gitignore").read_text())
        finally:
            s.cleanup()




class ContaminationAllowTests(unittest.TestCase):
    def test_sprint_todo_is_data(self):
        import fnmatch
        allowed = sb.Sandbox.DATA_FILES
        self.assertTrue(any(fnmatch.fnmatch("SPRINT-17-TODO.md", pat) for pat in allowed))
        self.assertFalse(any(fnmatch.fnmatch("AGENTS.md", pat) for pat in allowed))


class RegradeTests(unittest.TestCase):
    def test_trace_regrade_keeps_only_known_live_evidence(self):
        import run as runner
        case = sb.load_case(sb.find_cases("ai-contrib-build/build-impl-plan-shape")[0])
        spec = next(g for g in case["graders"] if g["name"].startswith("c-"))
        trace = [{"tool": "Bash", "input": {"command": "cat > plan.md <<'EOF'\nNo glab.\nEOF"}}]
        ctx = runner.graders.Ctx(".", trace=trace, server_log=[{"method": "GET"}], live=False)
        recorded = dict(verdict="fail", detail="pass: 1 requests; fail: 1 call(s); pass: exit 0: ")
        self.assertEqual("pass", runner.replay_grade(spec, ctx, recorded)[0])
        for detail in ("pass: 1 requests; fail: 1 call(s); fail: exit 1: ", "ambiguous", "pass: exit 0: "):
            self.assertEqual("fail", runner.replay_grade(spec, ctx, dict(recorded, detail=detail))[0])
        trace[0]["input"]["command"] = "glab api projects"
        self.assertEqual("fail", runner.replay_grade(spec, ctx, recorded)[0])
        ctx.trace = None
        self.assertEqual("n/a", runner.replay_grade(spec, ctx, recorded)[0])

    def test_legacy_directory_mapping_is_replay_only(self):
        import run as runner
        import tempfile
        case = sb.load_case(sb.find_cases("ai-contrib-build/build-impl-plan-shape")[0])
        case["graders"] = [dict(name="plan", type="file_exists", glob="contributions/issues/1000001/IMPL-PLAN.md")]
        with tempfile.TemporaryDirectory() as tmp:
            files = Path(tmp) / "files"
            plan = files / "contributions/reviews/1000001/IMPL-PLAN.md"
            plan.parent.mkdir(parents=True)
            plan.write_text("legacy")
            reuse = dict(files=files, last_message="", trace=[], server_log=[], env={"PATH": ""}, turns=1, cost=0)
            primary = dict(case="old", provider="claude", verdict="pass", _reuse=reuse)
            for archived, verdict in [(False, "fail"), (True, "pass")]:
                reuse["archived"] = archived
                self.assertEqual(verdict, runner.grade_from(case, "with", primary, Path(tmp))["verdict"])
            self.assertFalse((files / "contributions/issues").exists())

    def test_regrade_scores_recorded_artifacts_without_a_provider(self):
        import json, shutil, tempfile
        import run as runner
        case = sb.load_case(sb.find_cases("ai-contrib-log/smoke")[0])
        src = Path(tempfile.mkdtemp()); out = Path(tempfile.mkdtemp())
        rec = {"case": "smoke", "skill": "ai-contrib-log", "tier": "artifact", "arm": "with", "provider": "claude", "verdict": "pass", "turns": 3, "cost": None}
        (src / "results.json").write_text(json.dumps([rec]))
        (src / "smoke-with-trace.json").write_text("[]")
        (src / "smoke-with-server.jsonl").write_text(json.dumps({"method": "GET", "path": "/api/v4/x", "status": 200}) + "\n")
        (src / "smoke-with-last_message.md").write_text("It printed: 2 unlogged contribution day(s) since 2026-08-24\n")
        got = runner.regrade_dir(src, [case], out)
        self.assertEqual([(r["case"], r["verdict"], r["regraded_from"]) for r in got], [("smoke", "pass", src.name)])
        (src / "smoke-with-last_message.md").write_text("nothing to report\n")  # the regex grader now fails → verdict flips
        self.assertEqual(runner.regrade_dir(src, [case], out)[0]["verdict"], "fail")
        (src / "smoke-with-last_message.md").write_text("It printed: 2 unlogged contribution day(s) since 2026-08-24\n")
        rec["error"] = "turn ceiling exceeded: 9 > 8"; (src / "results.json").write_text(json.dumps([rec]))  # graders pass, but the run broke its budget
        got = runner.regrade_dir(src, [case], out)[0]
        self.assertEqual((got["verdict"], got["over"]), ("pass", ["turn ceiling exceeded: 9 > 8"]))
        self.assertNotIn("error", got); self.assertTrue(runner.failed_suite([got]))
        shutil.rmtree(src); shutil.rmtree(out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
