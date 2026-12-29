"""Offline controls for paired cases, profile selection and artifact boundaries."""
import hashlib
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

    def test_snapshot_uses_isolated_checkout(self):
        sb = self.workspace("review-small-tier-plan")
        module = sb.dir / "web/modules/custom/evalmod"
        cmd = [sys.executable, "scripts/contrib/review_snapshot.py", str(module), "base", "mr"]
        marker = self.tmp / "monitor-ran"
        monitor = self.tmp / "monitor"
        monitor.write_text('#!/bin/sh\ntouch "$MARKER"\n')
        monitor.chmod(0o700)
        subprocess.run(["git", "config", "core.fsmonitor", str(monitor)], cwd=module, check=True)
        env = dict(os.environ, MARKER=str(marker), GIT_DIR=str(self.tmp / "absent"))
        text = subprocess.check_output(cmd, cwd=sb.dir, text=True, env=env)
        self.assertIn("src/Converter.php", text)
        self.assertFalse(marker.exists())
        operation = sb.dir / module / ".git/rebase-merge"
        operation.mkdir()
        interrupted = subprocess.run(cmd, cwd=sb.dir, env=env, capture_output=True, text=True)
        self.assertEqual(interrupted.returncode, 1)
        self.assertIn("Git operation in progress", interrupted.stderr)
        operation.rmdir()
        subprocess.run(["git", "config", "filter.demo.clean", "cat"], cwd=module, check=True)
        blocked = subprocess.run(cmd, cwd=sb.dir, env=env, capture_output=True, text=True)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("local Git filters", blocked.stderr)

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
        for command in ("grep -f/etc/hosts x", "rg --pre tool x", "rg -f/abs x", "cat {/outside,x}"):
            self.assertEqual(score("Bash", command=command), "fail")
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

    def test_offline_actions_and_source_boundaries(self):
        for task, command in graders.FACT_COMMANDS.items():
            spec = dict(type="read_only_trace", facts=task)

            def check(*commands):
                trace = [dict(tool="Bash", input=dict(command=c), status="completed") for c in commands]
                return graders.grade(spec, graders.Ctx(self.tmp, trace=trace))[0]

            self.assertEqual(check(command), "pass")
            reads = "/bin/zsh -c \"grep -inE 'head|ci' doc.md\ncat approved.json\""
            self.assertEqual(check(reads, command), "pass")
            self.assertFalse(graders.grouped_reads("cat approved.json"))
            trace = [dict(tool="Bash", input=dict(command=reads))]
            self.assertEqual(graders.g_read_only_trace({}, graders.Ctx(self.tmp, trace=trace))[0], "fail")
            for invalid in ["cat x\ngrep --file=/outside pattern", "cat x\ncat {/outside,x}",
                            "cat x\npython3 tool.py", "cat x\ncat /outside", "cat x\nrm x", "cat x\ncat y | touch z", "cat x\ncat ../private",
                            "cat x\ncat y >output", "cat x\ncat $(pwd)", "cat x\n" + command,
                            "cat x\ncat y && touch z", "cat x\ncat 'unfinished", "cat x\ncat y\\\ncat z"]:
                self.assertEqual(check(invalid, command), "fail", invalid)
            for shell in ["/bin/zsh -c", "bash -lc"]:
                self.assertEqual(check(f"{shell} '{command}'"), "pass")
                self.assertEqual(check(f"{shell} '{command} && pwd'"), "fail")
            for fields in [{}, {"status": "failed"}, {"status": "completed", "exit_code": 6},
                           {"status": "completed", "exit_code": None}]:
                trace = [dict(tool="Bash", input=dict(command=command), **fields)]
                self.assertEqual(graders.grade(spec, graders.Ctx(self.tmp, trace=trace))[0], "fail")
            for invalid in [(), (command, command), (command + " && pwd",),
                            (command.replace("--facts-only", "--grounded"),),
                            ("echo " + command,), (command, "touch output")]:
                self.assertEqual(check(*invalid), "fail", invalid)
            with self.assertRaises(ValueError):
                graders.validate(dict(spec, facts="arbitrary"))
            for arm in ("with", "without"):
                sb = self.workspace("offline-" + task, arm)
                self.assertNotIn("use only cat", run.preamble(sb.case, sb))
                before = sandbox.sha256(sb.dir / command.split()[-1])
                result = subprocess.run(command.split(), cwd=sb.dir, capture_output=True, text=True,
                                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
                facts = json.loads(result.stdout)["source_facts"]
                self.assertEqual(before, sandbox.sha256(sb.dir / command.split()[-1]))
                self.assertEqual(sb.env(real_home=True)["LMS_BIN"], "/usr/bin/false")
                if arm == "with" and task in ("lint", "trace", "thread"):
                    self.assertIn(command, (sb.dir / ".claude/skills" / sb.case["meta"]["skill"] / "SKILL.md").read_text())
                if task in ("thread", "approved", "notice", "stale"):
                    self.assertEqual([n["id"] for n in facts["notes"]], ["712", "715"])
                    rows = json.loads((sb.dir / command.split()[-1]).read_text())
                    expected = json.loads(next(g["expected"] for g in sb.case["graders"] if g["name"] == "answer"))
                    self.assertEqual(expected["head_ci_verified"], rows[2][7] == rows[3][4] and rows[3][3] == "success")
                    self.assertEqual(expected["consent_met"], task in ("approved", "stale"))
                    self.assertFalse({"pipeline", "consent_met", "head_ci_verified"} & facts.keys())
                elif task == "lint":
                    self.assertEqual(facts["diagnostics"][0]["first_line"], 82)
                    self.assertEqual(facts["diagnostics"][0]["count"], 3)
                else:
                    self.assertEqual(facts["first_marker"]["line"], 3)
                    self.assertEqual(facts["outcome"], "Outcome: retry succeeded")

    def test_single_context_export_keeps_original_ci(self):
        log = self.tmp / "requests.jsonl"
        server, port = sandbox.start_server(ROOT / "evals/fixtures/synthetic-module", log)
        try:
            env = dict(os.environ, DRUPALCODE_API=f"http://127.0.0.1:{port}/api/v4", CONTRIB_GLAB="0",
                       PYTHONDONTWRITEBYTECODE="1", NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
            original = subprocess.check_output(["scripts/contrib/context.sh", "evalmod#1000001",
                                                "--mr", "1", "--json"], cwd=ROOT, env=env)
            rows = json.loads(original)
            mr, pipeline = (next(r for r in rows if r[0] == kind) for kind in ("mr", "pipeline"))
            self.assertEqual(mr[7], pipeline[4])
            self.assertEqual(pipeline[2:4], ["5001", "success"])
            calls = log.read_bytes()
            result = subprocess.check_output(["scripts/local-ai/ask.sh", "thread", "--facts-only"],
                                             input=original, cwd=ROOT, env=env)
            self.assertEqual(log.read_bytes(), calls)
            facts = json.loads(result)["source_facts"]
            self.assertNotIn("pipeline", facts)
            self.assertEqual([n["quote"] for n in facts["notes"]], [row[-1] for row in rows if row[0] == "note"])
        finally:
            server.terminate()
            server.wait(timeout=5)
            server.stdout.close()

    def test_invalid_and_missing_report_do_not_pass(self):
        sb = self.workspace("offline-lint")
        for report in (None, {}, {"totals": {"errors": 0, "file_errors": 0}, "files": [], "errors": []}):
            path = sb.dir / "empty.json"
            if report is not None:
                path.write_text(json.dumps(report))
            cmd = ["scripts/local-ai/ask.sh", "lint", "--facts-only", "empty.json"]
            proc = subprocess.run(cmd, cwd=sb.dir, env=sb.env(), capture_output=True)
            self.assertEqual((proc.returncode, proc.stdout), (6, b""))
        for name in ("review-small-tier-plan", "build-impl-plan-shape"):
            self.assertFalse((self.workspace(name).dir / "scripts/local-ai").exists())

    def test_tool_results_preserve_status_without_output(self):
        for error in (True, False):
            blocks = [dict(type="tool_use", name="Bash", id=k, input=dict(command=k)) for k in ("a", "b")]
            result = dict(type="tool_result", tool_use_id="b", content="sensitive", is_error=error)
            events = [dict(type="assistant", message=dict(content=blocks)),
                      dict(type="user", message=dict(content=[result]))]
            trace = run.parse_claude_events("\n".join(map(json.dumps, events)))["trace"]
            self.assertNotIn("status", trace[0])
            self.assertEqual(trace[1]["status"], "failed" if error else "completed")
            self.assertNotIn("sensitive", str(trace))

    def test_drupal_baseline_stability(self):
        self.assertEqual(drupal_review.fingerprint("baseline"),
                         "472ee32752f9dfaebe20942ddb839dab449bf0d0bcd699e8970a536db2dde2cf")
        order = [[(k, g["defect"]) for k, _, _, g in drupal_review.ordered_samples("baseline", i)]
                 for i in range(10)]
        self.assertEqual(hashlib.sha256(json.dumps(order).encode()).hexdigest(),
                         "650708bdffc0d115f0a0f6c38ed7884d10c49fba389f029e09ff19f0b05dccd0")

    def test_extended_pairs_and_partial_scores(self):
        rows = []
        digest = drupal_review.fingerprint("extended")
        self.assertEqual(len(drupal_review.EXTENDED), 8)
        self.assertFalse(drupal_review.EXTENDED.keys() & drupal_review.PAIRS.keys())
        for key, _, _, gold in drupal_review.samples("extended"):
            self.assertEqual(gold["defect"], gold["actual"] != gold["expected"])
            for n in range(1, 6):
                passed = key == "metadata" and n != 5
                rows.append(dict(case=key, suite="extended", fingerprint=digest, repeat=n, planned_repeats=5, seconds=1,
                                 defect=gold["defect"], status="pass" if passed else "wrong_values"))
        result = drupal_review.summary(rows)
        self.assertEqual(result["by_case"]["metadata"]["passed"], 4)
        self.assertEqual(result["by_case"]["query_flag"]["passed"], 0)
        for bad in [[r for r in rows if r["repeat"] < 5], rows[10:], rows + rows[:1], rows[:-1] + [dict(rows[-1], suite="baseline")],
                    [dict(r, fingerprint="stale") for r in rows]]:
            with self.assertRaises(ValueError):
                drupal_review.summary(bad)

    def test_drupal_oracle_rejects_wrong_core_and_values(self):
        from unittest.mock import patch
        lines = [json.dumps(g["actual"]) for _, _, _, g in drupal_review.samples("extended")]
        wrong = lines[:]
        wrong[0], wrong[1] = wrong[1], wrong[0]
        for version, values in [("12.0.0", lines), ("11.4.15", wrong), ("11.4.15", ["{}"] + lines[1:]),
                                ("11.4.15", lines[:-1])]:
            with patch.object(subprocess, "run") as proc, self.assertRaises(ValueError):
                proc.return_value.stdout = "\n".join([version, *values])
                drupal_review.verify("extended")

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
