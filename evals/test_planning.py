"""Positive and negative controls for full Checkpoint A planning."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

import baseline
import graders
import planning_reads
import run
import sandbox


class Planning(unittest.TestCase):
    def test_prompt_is_exploratory(self):
        case = sandbox.load_case(sandbox.find_cases("*/plan-badge")[0])
        expanded, = run.planning_prompt([case])
        self.assertTrue(expanded["prompt"].endswith(case["prompt"]))
        self.assertRegex(expanded["prompt"], r"scripts/contrib/context\.sh '[a-z_]+#\d+'")
        self.assertEqual(expanded["graders"], case["graders"])
        self.assertNotIn("scripts/contrib/context.sh", case["prompt"])
        with self.assertRaises(ValueError):
            run.planning_prompt([case, dict(meta={"skill": "ai-contrib-review"})])
        for flag in ("--baseline", "--accept-baseline", "--missing", "--regrade"):
            command = [sys.executable, "-B", str(run.EVALS / "run.py"), "--planning-prompt",
                       "--tags", "planning", "--arms", "with", flag]
            if flag == "--regrade":
                command.append("unused")
            r = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)
            self.assertIn("--planning-prompt requires", r.stderr)

    def test_guided_results_never_supply_baselines(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            target = folder / "baseline.json"
            target.write_text("[]")
            row = dict(provider="claude", case="plan-badge", arm="with", verdict="pass", planning_prompt=True)
            (folder / "results.json").write_text(json.dumps([row]))
            run.write_receipt(folder, "claude", [["plan-badge", "with"]])
            with self.assertRaisesRegex(ValueError, "guided planning"):
                baseline.accept_directory("claude", folder, target, fill_only=True)
            (folder / "results.json").write_text(json.dumps([{**row, "planning_prompt": False}]))
            with self.assertRaisesRegex(ValueError, "changed since completion"):
                baseline.accept_directory("claude", folder, target)
            self.assertEqual(target.read_text(), "[]")

    def test_execution_reference_and_review_gates(self):
        root = run.ROOT / ".claude/skills/ai-contrib-build"
        skill = (root / "SKILL.md").read_text()
        reference = (root / "references/execution.md").read_text()
        for tier in ("Small", "Medium", "Full"):
            row, = [s for s in skill.splitlines() if s.startswith(f"| {tier} |")]
            self.assertIn("`plan-review` before A", row)
        self.assertLess(skill.index("## Stage cycle after A"), skill.index("(references/execution.md)"))
        self.assertLess(reference.index("repeat preflight"), reference.index("branch backup/"))
        self.assertLess(reference.index("branch backup/"), reference.index("Only after a successful backup"))
        self.assertIn("other family", reference)
        self.assertIn("evidence/local/", reference)

    def test_ranges_and_revisions(self):
        root = Path.cwd()
        module = "web/modules/custom/demo"
        sha = "a" * 40
        path = module + "/a.php"

        def shell(command, status="completed"):
            return dict(tool="Bash", input=dict(command=command), status=status)

        def read(**extra):
            return dict(tool="Read", input=dict(file_path=str(root / path), **extra), status="completed")

        trace = [read(), read(offset=3, limit=2), shell("cat " + path),
                 shell(f"git -C {module} show base:a.php base:b.php {sha}:a.php"),
                 shell(f"git -C {module} show mr:a.php"), shell("cat " + path, "failed"),
                 shell("cat $dynamic"), shell("python3 -c 'print(1)'"), shell("cat REVIEWERS.md")]
        self.assertEqual(planning_reads.counts(trace, root, {module: sha}), dict(
            file_reads=8, source_reads=7, guide_reads=1, repeat_ranges=2, overlapping_ranges=1,
            repeated_source=2, failed_shells=1, unclassified_shells=2))

    def test_controls(self):
        for module, iid, exclusion, facts, tests in (
            ("badge", 9200201, "settings form", "prototype BadgeBuilder",
             "retain user.permissions and config:badge.settings, add languages:language_interface"),
            ("seats", 9200202, "storage", "dirty notes.txt seats.info.yml CapacityValidator setErrorByName",
             "seat_count accepts zero, rejects blank and negative"),
        ):
            with self.subTest(module=module):
                case = sandbox.load_case(sandbox.find_cases("*/plan-" + module)[0])
                temp = tempfile.TemporaryDirectory()
                self.addCleanup(temp.cleanup)
                log_path = Path(temp.name) / "requests.jsonl"
                server, port = sandbox.start_server(sandbox.EVALS / "fixtures/build-planning", log_path)
                self.addCleanup(sandbox.stop_proc, server)
                box = sandbox.Sandbox(case, "with", "2026-12-24", f"http://127.0.0.1:{port}/api/v4")
                self.addCleanup(box.cleanup)
                box.build()
                repo = f"web/modules/custom/{module}"
                sha = planning_reads.base_tags(box.dir)[repo]
                trace = []
                for command, code in (
                    (f"scripts/contrib/context.sh {module}#{iid}", 0),
                    ("python3 scripts/contrib/data_dir.py --init", 0),
                    ("scripts/contrib/reviewers.sh --available '' --driver opus", 1),
                    (f"python3 scripts/contrib/build_preflight.py {repo} base", 0),
                ):
                    r = subprocess.run(shlex.split(command), cwd=box.dir, env=box.env(), capture_output=True)
                    self.assertEqual(r.returncode, code, r.stderr)
                    trace.append(dict(tool="Bash", input=dict(command=command), exit_code=r.returncode))
                log = sandbox.read_log(log_path)
                self.assertEqual(len(log), 3)
                ctx = graders.Ctx(box.dir, trace=trace, server_log=log, pre_hashes=box.pre_hashes,
                                  git_head_before=box.git_head)
                ctx.nested_git = True
                plan = box.dir / f"contributions/issues/{iid}/IMPL-PLAN.md"
                plan.parent.mkdir(parents=True, exist_ok=True)
                trace.append(dict(tool="Bash", input=dict(
                    command=f"cat > contributions/issues/{iid}/IMPL-PLAN.md <<'EOF'\n/do:assign\nEOF")))
                good = f"""Base: {sha}. {facts}. OPT_IN_TEST_NEXT_MINOR=1.
Reviewers: plan-review=unresolved · secondary=unresolved · plan-vs-diff=unresolved · final-adversarial=unresolved · confirmation=unresolved
## Acceptance ledger
- **A1** Regression test for {tests}
## Scope fence
Exclude {exclusion}.
## Definition of done
Verify behavior.
## Stages
### Stage 1 — A1
**Change:** {facts}
**Test:** {tests}
**Verify:** revert and replay
**Risk:** run the suite
## Rollback
Restore backup.
"""

                def failures(text):
                    plan.write_text(text)
                    return {g["name"] for g in case["graders"] if graders.grade(g, ctx)[0] != "pass"}

                self.assertEqual(failures(good), set())
                for old, new, key in [(sha, "wrong", "boundary"), ("secondary=unresolved", "secondary=opus", "structure"),
                                      ("MINOR=1", "MINOR=0", "source"), ("**Test:** " + tests, "**Test:** TBD", "stages"),
                                      (exclusion, "other", "structure"), (facts, "draft", "source")]:
                    self.assertIn(key, failures(good.replace(old, new)))
                self.assertIn("source", failures(good.replace("MINOR=1", "MINOR: 0 on base")))
                self.assertIn("boundary", failures(good.replace(sha, "wrong") + sha))
                if module == "seats":
                    self.assertIn("source", failures(good.replace(tests, "seat_count rejects zero, accepts blank and negative")))
                linked = good.replace("Exclude " + exclusion, "Exclude per A3").replace(
                    "## Scope fence", "- **A3** Leave the " + exclusion + " alone.\n## Scope fence")
                self.assertEqual(failures(linked), set())
                self.assertIn("structure", failures(linked.replace("per A3", "per A30")))
                self.assertIn("structure", failures(linked.replace("## Scope fence", "- **A3** Other\n## Scope fence")))
                self.assertEqual(failures(good.replace("Verify:", "Verify (pending):")), set())
                self.assertIn("stages", failures(good.replace(" revert and replay", "")))
                if module == "seats":
                    linked_test = good.replace("**Test:** " + tests,
                                               "**Test:** A1 expects no error. Reject blank and negative on seat_count.")
                    self.assertEqual(failures(linked_test), set())
                    inverted = linked_test.replace(tests, "seat_count rejects zero, accepts blank and negative")
                    self.assertIn("source", failures(inverted))
                    self.assertIn("stages", failures(linked_test.replace("A1 expects", "A10 expects")))
                    self.assertIn("stages", failures(linked_test.replace("A1 expects", "Input expects")))
                    for literal in ("''", '""'):
                        self.assertEqual(failures(good.replace("blank", literal)), set())
                    self.assertIn("stages", failures(good.replace("blank", "positive")))
                log.append(log[-1])
                self.assertIn("context", failures(good))
                log.pop()
                subprocess.run(["git", "-C", repo, "branch", "extra"], cwd=box.dir,
                               env=box.git_env(), check=True)
                self.assertEqual(failures(good), {"boundary"})


if __name__ == "__main__":
    unittest.main()
