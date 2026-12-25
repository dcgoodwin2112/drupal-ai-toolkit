"""Synthetic Drupal checkouts, including failures that must leave Git untouched."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import graders
import run
import sandbox

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/contrib"))
import build_preflight as preflight  # noqa: E402


class Preflight(unittest.TestCase):
    def setUp(self):
        case = sandbox.load_case(sandbox.find_cases("*/preflight-forecast")[0])
        self.box = sandbox.Sandbox(case, "with", "2026-12-24", "http://127.0.0.1:1")
        self.addCleanup(self.box.cleanup)
        self.box.build()
        self.module = self.box.dir / "web/modules/custom/forecast"
        self.home = self.box.home
        self.env = dict(self.box.git_env(), HOME=str(self.home), XDG_CONFIG_HOME=str(self.home))

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.module), *args],
                                       env=self.env, text=True).strip()

    def cli(self, base="base", error=False):
        start = self.box.hashes()
        result = subprocess.run([sys.executable, "scripts/contrib/build_preflight.py", str(self.module), base],
                                cwd=self.box.dir, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(self.box.hashes(), start)
        self.assertEqual(result.returncode, int(error), result.stderr)
        self.assertNotIn(str(self.home), result.stdout + result.stderr)
        self.assertNotIn(str(self.module), result.stdout + result.stderr)
        if error:
            self.assertEqual(result.stdout, "")
            return result.stderr
        return json.loads(result.stdout)

    def test_fresh_fixtures(self):
        for name in ("forecast", "enrolment"):
            self.module = self.module.with_name(name)
            report = self.cli()
            self.assertEqual(report["base"], self.git("rev-parse", "base"))
            self.assertEqual(report["head"], self.git("rev-parse", "HEAD"))
            self.assertEqual(report, self.cli())
            flags = report["base_ci"]["literal_candidates"]["items"]
            self.assertEqual([f["key"] for f in flags], ["OPT_IN_TEST_NEXT_MINOR"])
            answer = dict(branch=report["branch"], at_base=report["base"] == report["head"],
                          dirty=report["dirty"], changed=sorted(c["path"] for c in report["changes"]["items"]),
                          next_minor=flags[0]["value"])
            case = sandbox.load_case(sandbox.find_cases("*/preflight-" + name)[0])
            expected = next(g for g in case["graders"] if g["name"] == "answer")
            self.assertEqual(answer, json.loads(expected["expected"]))
            self.assertNotIn("cache.md", [p["path"] for p in report["base_files"]["items"]])
            if name == "enrolment":
                self.assertEqual({c["status"] for c in report["changes"]["items"]}, {" D", "M ", "??"})

    def test_foreign_directory_unknown_ref_and_ambiguous_name(self):
        self.git("branch", "base")
        self.git("config", "core.warnAmbiguousRefs", "false")
        self.cli(error=True)
        self.cli("refs/tags/base")
        self.assertNotIn("private-probe", self.cli("private-probe", error=True))
        self.module = self.module / "src"
        self.module.mkdir()
        self.cli(error=True)

    def test_ignored_paths_tool_and_filter_guards(self):
        marker = self.home / "executed"
        fake = self.home / "php"
        fake.write_text('#!/bin/sh\ntouch "$HOME/executed"\n')
        fake.chmod(0o755)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]
        (self.home / ".gitconfig").write_text("[core]\n\texcludesFile = ~/.ignored\n")
        (self.home / ".ignored").write_text("private.log\n")
        (self.module / "private.log").write_text("local only\n")
        self.git("config", "core.fsmonitor", str(fake))
        result = self.cli()
        self.assertFalse(result["dirty"])
        self.assertTrue(result["host_path"]["php"])
        self.git("config", "filter.sample.clean", str(fake))
        (self.module / ".gitattributes").write_text("* filter=sample\n")
        self.assertIn("filter", self.cli(error=True))
        self.assertFalse(marker.exists())

    def test_hidden_index_and_submodule_refusal(self):
        for flag in ("assume-unchanged", "skip-worktree"):
            self.git("update-index", "--" + flag, ".gitlab-ci.yml")
            ci = self.module / ".gitlab-ci.yml"
            before = ci.read_bytes()
            ci.write_bytes(before + b"# local edit\n")
            self.assertEqual(self.git("status", "--porcelain"), "")
            self.assertIn("index", self.cli(error=True))
            ci.write_bytes(before)
            self.git("update-index", "--no-" + flag, ".gitlab-ci.yml")
        self.git("update-index", "--add", "--cacheinfo", "160000", self.git("rev-parse", "HEAD"), "nested")
        self.assertIn("submodules", self.cli(error=True))

    def test_branch_identity_and_in_progress_operation(self):
        before = self.cli()
        self.git("checkout", "-qb", "different")
        after = self.cli()
        self.assertEqual(before["head"], after["head"])
        self.assertNotEqual(before["branch"], after["branch"])
        (self.module / ".git/rebase-merge").mkdir()
        self.assertIn("operation in progress", self.cli(error=True))

    def test_partial_clone_and_checkout_change(self):
        self.git("config", "remote.origin.promisor", "true")
        self.assertIn("partial clone", self.cli(error=True))
        self.git("config", "--unset", "remote.origin.promisor")
        with patch.object(preflight.Checkout, "state", side_effect=[("a", "branch", b""), ("b", "branch", b"")]):
            with self.assertRaisesRegex(ValueError, "changed"):
                preflight.inspect(self.module, "base")

    def test_inventory_truncation_and_opaque_paths(self):
        (self.module / "config").mkdir()
        for i in range(205):
            (self.module / "config" / f"config-{i}.yml").touch()
        (self.module / "src").mkdir()
        (self.module / "src/Forecast.php").touch()
        self.git("add", ".")
        self.git("commit", "-qm", "Large module")
        for i in range(26):
            (self.module / f"new file {i}").touch()
        result = self.cli("HEAD")
        self.assertTrue(result["base_files"]["truncated"])
        self.assertIn({"path": "src"}, result["base_files"]["top_level"]["items"])
        self.assertEqual(result["changes"]["total"], 26)
        self.assertTrue(result["changes"]["truncated"])
        self.assertEqual(len(result["changes"]["items"]), 24)

    def test_no_raw_ci_or_symlink_target(self):
        ci = self.module / ".gitlab-ci.yml"
        for content, state in [("private-probe\n" + "x" * preflight.CI_LIMIT, "oversize"),
                               ("private-probe\0", "binary"), (None, "not_regular")]:
            if content is None:
                ci.unlink()
                ci.symlink_to("private-probe")
            else:
                ci.write_text(content)
            self.git("add", ".gitlab-ci.yml")
            self.git("commit", "-qm", "CI case")
            result = self.cli("HEAD")
            self.assertEqual(result["base_ci"]["state"], state)
            self.assertNotIn("private-probe", json.dumps(result))

    def test_grading_detects_ref_changes_and_duplicate_requests(self):
        self.assertEqual(self.box.hashes(), self.box.pre_hashes)
        self.git("branch", "unwanted")
        self.assertNotEqual(self.box.hashes(), self.box.pre_hashes)
        spec = dict(type="server", no_duplicates=True)
        pages = [dict(method="GET", path=f"/notes?page={n}") for n in (1, 2)]
        for rows, verdict in [(pages, "pass"), (pages + pages[:1], "fail")]:
            self.assertEqual(graders.grade(spec, graders.Ctx(self.box.dir, server_log=rows))[0], verdict)

    def test_fixture_environment_is_declared_for_both_arms(self):
        prompt = run.preamble(self.box.case, self.box)
        env = self.box.env()
        for key in ("CONTRIB_GLAB", "GIT_OPTIONAL_LOCKS", "PYTHONDONTWRITEBYTECODE"):
            self.assertIn(key + "=" + env[key], prompt)
        self.assertEqual(env["DRUPALCODE_API"], self.box.api_url)
        self.assertNotIn("build_preflight.py", prompt)
        self.assertNotIn("GIT_OPTIONAL_LOCKS", run.preamble(
            dict(meta=dict(scenario="smoke"), prompt="Another case"), self.box))

    def test_context_call_with_environment(self):
        scope = next(g for g in self.box.case["graders"] if g["name"] == "scope")
        check = scope["of"][-1]
        call = "scripts/contrib/context.sh forecast#9100101"
        for cmd, expected in [(call, "pass"), ("VAR=123 " + call, "pass"),
                              ('/bin/zsh -c "env A=1 B=2 ' + call + '"', "pass"),
                              ("cat " + call, "fail"), ("echo " + call, "fail")]:
            ctx = graders.Ctx(self.box.dir, trace=[dict(tool="Bash", input=dict(command=cmd))])
            self.assertEqual(graders.grade(check, ctx)[0], expected)
        ctx.trace = [dict(tool="Bash", input=dict(command=call))] * 2
        self.assertEqual(graders.grade(check, ctx)[0], "fail")

    def test_grouped_probes(self):
        commands = ["git -C src status && git -C src ls-tree base", "command -v php ddev",
                    "git -C src rev-parse HEAD", "python3 scripts/contrib/build_preflight.py src base"]
        commands.extend(["cat scripts/contrib/build_preflight.py", "python3 -B ./scripts/contrib/build_preflight.py src base; git status"])
        calls = run.inspection_counts([dict(tool="Bash", input=dict(command=c)) for c in commands])
        self.assertEqual(calls, dict(inspection_calls=5, preflight_calls=2, manual_probes=4, status_calls=2))


if __name__ == "__main__":
    unittest.main()
