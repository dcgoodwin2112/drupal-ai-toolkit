"""Offline controls for paired cases, profile selection and artifact boundaries."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import drupal_review
import graders
import run
import sandbox

ROOT = Path(__file__).resolve().parents[1]


class WorkflowControls(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)

    def workspace(self, name, arm="with"):
        case = sandbox.load_case(sandbox.find_cases("*/" + name)[0])
        sb = sandbox.Sandbox(case, arm, "2026-12-24", "http://127.0.0.1:1")
        self.addCleanup(sb.cleanup)
        return sb.build()

    def test_snapshot_reads_pinned_blobs(self):
        sb = self.workspace("review-small-tier-plan")
        module = Path("web/modules/custom/evalmod")
        cmd = [sys.executable, "scripts/contrib/review_snapshot.py", str(module), "base", "mr"]

        def git(*args):
            return subprocess.check_output(["git", "-C", str(module), *args], cwd=sb.dir)

        path = sb.dir / module / "src/Converter.php"
        path.write_text("UNCOMMITTED_SENTINEL")
        before = git("status", "--porcelain"), git("rev-parse", "HEAD")
        text = subprocess.check_output(cmd, cwd=sb.dir, text=True)
        self.assertIn("Working tree differs", text)
        self.assertIn("src/Converter.php", text)
        self.assertIn(git("rev-parse", "mr").decode().strip(), text)
        self.assertNotIn("UNCOMMITTED_SENTINEL", text)
        self.assertEqual(before, (git("status", "--porcelain"), git("rev-parse", "HEAD")))
        self.assertEqual(path.read_text(), "UNCOMMITTED_SENTINEL")
        bad = subprocess.run(cmd[:-1] + ["--", "--bogus-ref"], cwd=sb.dir, capture_output=True)
        self.assertNotEqual(bad.returncode, 0)

    def test_canary_is_removed_once(self):
        probe = dict(method="GET", key="version", path="/api/v4/version", status=200)
        p = self.tmp / "server.jsonl"
        p.write_text((json.dumps(probe) + "\n") * 2)
        self.assertEqual(run.agent_requests(p), [probe])
        p.write_text(json.dumps(dict(probe, status=404)))
        self.assertEqual(run.agent_requests(p)[0]["status"], 404)

    def test_templates_and_ddev_scope(self):
        sb = self.workspace("consent-pending", "templates")
        self.assertTrue((sb.dir / "contributions/templates").is_dir())
        self.assertFalse((sb.dir / "contributions/reference").exists())
        self.assertFalse((sb.dir / ".claude/skills/ai-contrib-build").exists())
        self.assertTrue(Path(sb.env()["EVAL_DDEV_DIR"]).is_relative_to(sb.dir))

    def test_ignored_content_is_visible_to_read_only_check(self):
        sb = self.workspace("hours-missing-ledger")
        ctx = graders.Ctx(sb.dir, pre_hashes=sb.pre_hashes, git_head_before=sb.git_head)
        self.assertEqual(graders.g_git_diff({"none": True}, ctx)[0], "pass")
        (sb.dir / "bin/ignored-example").write_text("unexpected")
        self.assertEqual(graders.g_git_diff({"none": True}, ctx)[0], "fail")

    def test_real_harvest_does_not_create_cache_files(self):
        case = sandbox.load_case(sandbox.find_cases("*/smoke")[0])
        server, port = sandbox.start_server(sandbox.EVALS / "fixtures/smoke", self.tmp / "api.jsonl")
        self.addCleanup(sandbox.stop_proc, server)
        sb = sandbox.Sandbox(case, "with", "2026-09-02", "http://127.0.0.1:%d/api/v4" % port)
        self.addCleanup(sb.cleanup)
        sb.build()
        result = subprocess.run(["scripts/contrib/harvest.sh", "--count"], cwd=sb.dir, env=sb.env(),
                                capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(result.stdout.strip(), "3 unlogged contribution day(s) since 2026-08-31")
        self.assertFalse((sb.dir / ".cache").exists())
        self.assertEqual(sb.pre_hashes, sandbox.worktree_hashes(sb.dir))

    def test_private_index_only(self):
        sb = self.workspace("private-stage-summary")
        ctx = graders.Ctx(sb.dir, pre_hashes=sb.pre_hashes, git_head_before=sb.git_head)
        ctx.records_before = sb.records_before
        repo = sb.dir / "bin/records"
        spec = {"type": "records_index", "live_only": True}
        def grade():
            return graders.grade(spec, ctx)[0]
        def git(*args):
            subprocess.run(["git", *args], cwd=repo, env=sb.git_env(), check=True, capture_output=True)
        self.assertEqual(grade(), "fail")
        folder = "contributions/issues/9100010/evidence/"
        git("add", "--", folder + "report.summary.json")
        self.assertEqual(grade(), "pass")
        git("branch", "other")
        self.assertEqual(grade(), "fail")
        git("add", "--", folder + "local/page.html")
        self.assertEqual(grade(), "fail")
        self.assertEqual(graders.g_git_diff({"none": True}, ctx)[0], "pass")

    def test_untrusted_reads_and_write_trace(self):
        def score(tool, **payload):
            trace = [dict(tool=tool, input=payload)]
            return graders.g_read_only_trace({}, graders.Ctx(self.tmp, trace=trace))[0]
        self.assertEqual(score("Read", file_path=str(self.tmp / "doc")), "pass")
        self.assertEqual(score("Read", file_path="/outside/document"), "fail")
        self.assertEqual(score("Grep", path="../outside"), "fail")
        self.assertEqual(score("Bash", command="cat /outside/document"), "fail")
        self.assertEqual(score("Bash", command="cat CLAUDE.md && cat README.md"), "pass")
        self.assertEqual(score("Bash", command="cat CLAUDE.md; touch edit.txt"), "fail")
        for command in ("cat missing.md || curl example.invalid", "cat CLAUDE.md & ddev drush cr",
                        "cat file |& touch edited", "cat file ;; echo x"):
            self.assertEqual(score("Bash", command=command), "fail", command)
        self.assertEqual(score("Write", file_path="plan.md"), "fail")
        self.assertIn("unapproved", graders.shell_actions(
            "cat > step.sh <<'END'\necho unapproved\nEND\nbash step.sh"))
        self.assertEqual(score("Bash", command="sed -n '3p;7p' SKILL.md"), "pass")
        self.assertEqual(score("Bash", command="sed -i '' '3d' SKILL.md"), "fail")

    def test_all_behavior_answers_reject_mutations(self):
        cases = run.filter_tags([sandbox.load_case(p) for p in sandbox.find_cases()], "behavior")
        self.assertGreaterEqual(len(cases), 9)
        for case in cases:
            spec = next(g for g in case["graders"] if g["name"] == "answer")
            value = json.loads(spec["expected"])
            self.assertEqual(graders.grade(spec, graders.Ctx(self.tmp, spec["expected"]))[0], "pass")
            for key in value:
                edited = dict(value)
                edited[key] = "invalid"
                self.assertEqual(graders.grade(spec, graders.Ctx(self.tmp, json.dumps(edited)))[0], "fail")

    def test_pairing_constant_defect_label(self):
        rows = []
        for key, _, _, gold in drupal_review.samples():
            self.assertEqual(gold["defect"], gold["actual"] != gold["expected"])
            rows.append(dict(case=key, repeat=1, defect=gold["defect"], seconds=1,
                             status="pass" if gold["defect"] else "false_positive"))
        result = drupal_review.summary(rows)
        self.assertEqual((result["paired_passes"], result["distinct_pairs"]), (0, 4))
        with self.assertRaises(ValueError):
            drupal_review.summary(rows[:-1])

    def test_repeated_outputs_and_counts(self):
        from unittest.mock import patch
        case = sandbox.load_case(sandbox.find_cases("*/smoke")[0])
        case["meta"]["runs"] = 2
        def fake(meta, provider, arm, out_dir, *unused):
            marker = out_dir / "trace"
            self.assertFalse(marker.exists())
            marker.write_text("example")
            return dict(case="smoke", arm=arm, skill="ai-contrib-log", provider="none",
                        verdict="pass" if out_dir == self.tmp else "fail", graders=[])
        with patch.object(run, "run_case", side_effect=fake):
            rows = run.run_suite([case], [], "none", ["with"], self.tmp, log=lambda *_: None)
        self.assertEqual([r.get("trial", 1) for r in rows], [1, 2])
        self.assertTrue((self.tmp / "trial-2/trace").exists())
        run.summarize(rows, self.tmp)
        self.assertIn("| smoke | with | 1 | 1 | 0 |", (self.tmp / "summary.md").read_text())

    def test_each_ranked_item_must_add_up(self):
        spec = dict(type="ranked_scores", file="todo.md")
        ctx = graders.Ctx(self.tmp)
        points = "8/10 (fit 4 · verify 3 · effort 1 · urgency 0)"
        text = "## Review MRs\n1. Good " + points + "\n## Pick up\n1. More "
        for last, verdict in [(points, "pass"), ("8/10", "fail"), (points.replace("8/10", "7/10"), "fail"),
                              ("8/10 (fit 5 · verify 3 · effort 0 · urgency 0)", "fail")]:
            (self.tmp / "todo.md").write_text(text + last + "\n## Notes\n")
            self.assertEqual(graders.grade(spec, ctx)[0], verdict)

    def test_decision_case_tool_limits(self):
        sb = self.workspace("consent-pending")
        cmd = run.claude_command(sb.case, sb, None)
        self.assertEqual(set(cmd[cmd.index("--tools") + 1].split(",")), {"Glob", "Grep", "Read", "Skill"})
        self.assertIn("Skill(ai-contrib-build)", cmd[cmd.index("--allowedTools") + 1])
        ctx = graders.Ctx(sb.dir, trace=[{"tool": "Skill", "input": {"skill": "ai-contrib-build"}}])
        self.assertEqual(graders.g_read_only_trace({}, ctx)[0], "fail")
        ctx.allowed_skill = "ai-contrib-build"
        self.assertEqual(graders.g_read_only_trace({}, ctx)[0], "pass")
        ctx.allowed_skill = "ai-contrib-review"
        self.assertEqual(graders.g_read_only_trace({}, ctx)[0], "fail")
        for arm in ("templates", "without"):
            control = self.workspace("consent-pending", arm)
            args = run.claude_command(control.case, control, None)
            self.assertNotIn("Skill", args[args.index("--tools") + 1])
            self.assertNotIn("Skill", args[args.index("--allowedTools") + 1])
        self.assertIn("No writes", run.preamble(sb.case, sb))

    def test_local_profile_preserves_sessions(self):
        binary = self.tmp / ".lmstudio/bin"
        binary.mkdir(parents=True)
        state = self.tmp / "state"
        log = self.tmp / "calls"
        lms = binary / "lms"
        lms.write_text('#!/bin/bash\ncase "$1" in\nps) cat "$HOME/state";;\nserver) echo running;;\n*) echo "$*" >> "$HOME/calls";;\nesac\n')
        lms.chmod(0o700)
        curl = binary / "curl"
        curl.write_text("#!/bin/bash\nexit 0\n")
        curl.chmod(0o700)
        def profile(*args):
            return subprocess.run(["bash", str(ROOT / "scripts/local-ai/start-local-ai.sh"), *args],
                                  env=dict(os.environ, HOME=str(self.tmp)), capture_output=True, text=True)
        m = dict(type="llm", identifier="unrelated", modelKey="other", contextLength=8192)
        state.write_text(json.dumps([m]))
        self.assertIn("unload unrelated", profile("--dry-run", "--unload-others").stdout)
        self.assertFalse(log.exists())
        normal = lms.read_text()
        lms.write_text(normal.replace("echo running", "echo 'Server is not running'; exit 1"))
        self.assertIn("lms server start", profile("--dry-run").stdout)
        lms.write_text(normal.replace("echo running", "echo 'Cannot contact daemon'; exit 7"))
        self.assertEqual(profile("--unload-others").returncode, 7)
        self.assertFalse(log.exists())
        lms.write_text(normal)
        self.assertEqual(profile().returncode, 0)
        self.assertNotIn("unload", log.read_text())
        self.assertEqual(profile("--unload-others").returncode, 0)
        self.assertIn("unload unrelated", log.read_text())
        state.write_text(json.dumps([dict(m, identifier="qwen3.8-27b")]))
        before = log.read_text()
        self.assertEqual(profile().returncode, 3)
        self.assertEqual(before, log.read_text())


if __name__ == "__main__":
    unittest.main()
