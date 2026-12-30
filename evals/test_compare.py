#!/usr/bin/env python3
import subprocess
import tempfile
import unittest
from pathlib import Path

import compare


def row(case="a", verdict="pass", **extra):
    return dict(case=case, verdict=verdict, **extra)


class CompareTests(unittest.TestCase):
    def test_only_the_guidance_comes_from_the_old_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, old, new = (Path(tmp) / n for n in ("repo", "old", "new"))
            for d in (repo / "evals", repo / "scripts/contrib", old, new):
                d.mkdir(parents=True)
            def write(guide, runner):
                (repo / "REVIEWERS.md").write_text(guide)
                (repo / "scripts/contrib/x.sh").write_text(guide)
                (repo / "evals/run.py").write_text(runner)
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
            write("one", "old runner")
            for args in (["init", "-q"], ["add", "-A"], [*identity, "commit", "-qm", "one"]):
                subprocess.run(["git", *args], cwd=repo, check=True)
            write("two", "new runner")
            (repo / "scripts/contrib/added.sh").write_text("untracked")
            compare.export("HEAD", old, repo)
            compare.export(compare.WORKTREE, new, repo)
            self.assertEqual((old / "REVIEWERS.md").read_text(), "one")
            self.assertEqual((old / "evals/run.py").read_text(), "new runner")
            inside, outside = compare.differences(old, new)
            self.assertEqual(inside, ["REVIEWERS.md", "scripts/contrib/added.sh", "scripts/contrib/x.sh"])
            self.assertEqual(outside, [])
            subprocess.run(["git", "update-index", "--skip-worktree", "REVIEWERS.md"], cwd=repo, check=True)
            compare.export(compare.WORKTREE, new, repo)
            self.assertEqual((new / "REVIEWERS.md").read_text(), "one")
            (new / "evals/run.py").write_text("drift")
            self.assertEqual(compare.differences(old, new)[1], ["evals/run.py"])

    def test_a_shared_run_is_started_once(self):
        find = lambda n: compare.sb.find_cases("ai-contrib-review/" + n)  # noqa: E731
        both = compare.case_groups(find("review-small-tier-plan") + find("review-fix-labeled"))
        self.assertEqual(both, {"ai-contrib-review/review-small-tier-plan": ["ai-contrib-review/review-small-tier-plan", "ai-contrib-review/review-fix-labeled"]})
        self.assertEqual(both, compare.case_groups(find("review-fix-labeled")))

    def test_grader_counts_skip_incomplete_runs(self):
        graders = [dict(name="a", verdict="pass"), dict(name="b", verdict="fail")]
        got = compare.grader_table([row(verdict="fail", graders=graders)], [row(verdict="error", graders=[])])
        self.assertIn("| a | a | 1/1 | 0/0 |", got)
        self.assertIn("| a | b | 0/1 | 0/0 |", got)

    def test_fisher(self):
        self.assertAlmostEqual(compare.fisher(0, 5, 5, 5), 2 / 252)
        self.assertAlmostEqual(compare.fisher(2, 5, 4, 5), .5238, 3)
        self.assertEqual(compare.fisher(5, 5, 5, 5), 1.0)

    def test_small_differences_are_not_called(self):
        def side(passed):
            return compare.tally([row()] * passed + [row(verdict="fail")] * (5 - passed))["a"]
        self.assertIn("no clear difference", compare.verdict(side(2), side(4)))
        self.assertIn("better", compare.verdict(side(0), side(5)))
        self.assertIn("worse", compare.verdict(side(5), side(0)))

    def test_errors_are_incomplete_and_not_failures(self):
        got = compare.tally([row(), row(verdict="error"), row(verdict="contaminated"), row(verdict="fail", over=["turn"])])["a"]
        self.assertEqual((got["passed"], got["graded"], got["incomplete"], got["over"]), (1, 2, 2, 1))
        self.assertEqual(compare.verdict(got, got), "incomplete")
        self.assertIn("incomplete", compare.table({"a": got}, {}))


if __name__ == "__main__":
    unittest.main()
