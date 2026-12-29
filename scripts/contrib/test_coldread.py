#!/usr/bin/env python3
"""Offline tests for coldread.py (no model call). Run: python3 scripts/contrib/test_coldread.py"""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coldread  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo)] + list(args), check=True, capture_output=True, text=True, env=GIT_ENV).stdout.strip()


def make_repo(path, files, message="base"):
    path.mkdir(parents=True)
    git(path, "init", "-q")
    commit(path, files, message)
    return git(path, "rev-parse", "HEAD")


def commit(path, files, message):
    for name, body in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(body)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", message)
    return git(path, "rev-parse", "HEAD")


def stream(*events):
    return "\n".join(json.dumps(e) for e in events)


def assistant(model="claude-opus-5-6", tool=None, inp=None, tid="t1"):
    content = [{"type": "tool_use", "id": tid, "name": tool, "input": inp}] if tool else [{"type": "text", "text": "x"}]
    return {"type": "assistant", "session_id": "sid-1", "message": {"model": model, "content": content}}


def tool_result(tid, body, error=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": error, "content": body}]}}


def result(text, cost=1.5, turns=7, error=False, subtype="success"):
    return {"type": "result", "result": text, "total_cost_usd": cost, "num_turns": turns, "is_error": error, "subtype": subtype}


FINDINGS = '```json\n{"findings": [{"title": "t", "file": "a.php", "line": 1, "severity": "nit", "claim": "c"}]}\n```'


class ColdReadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.tmp)]))

    # ---- export

    def module(self, where="module"):
        repo = self.tmp / where
        base = make_repo(repo, {"module.info.yml": "name: M\n", "src/A.php": "<?php\n// one\n"})
        head = commit(repo, {"src/A.php": "<?php\n// two\n", "docs/new.md": "new\n"}, 'Say "two" instead')
        return repo, base, head

    def test_export_has_tree_diff_and_commits_and_no_git(self):
        repo, base, head = self.module()
        mr = coldread.export(repo, base, head, self.tmp / "work", repo_root=self.tmp / "elsewhere")
        self.assertEqual("<?php\n// two\n", (mr / "src/A.php").read_text())
        self.assertTrue((mr / "docs/new.md").exists())
        self.assertFalse((mr / ".git").exists())
        diff = (mr / ".mr/MR.diff").read_text()
        self.assertIn("-// one", diff)
        self.assertIn("+// two", diff)
        self.assertIn('Say "two" instead', (mr / ".mr/COMMITS.txt").read_text())

    def test_export_leaves_the_clone_untouched(self):
        repo, base, head = self.module()
        git(repo, "checkout", "-q", base)
        before = (git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain"))
        coldread.export(repo, base, head, self.tmp / "work", repo_root=self.tmp / "elsewhere")
        self.assertEqual(before, (git(repo, "rev-parse", "HEAD"), git(repo, "status", "--porcelain")))

    def test_export_refuses_a_directory_inside_the_repository(self):
        repo, base, head = self.module()
        with self.assertRaises(SystemExit):
            coldread.export(repo, base, head, self.tmp / "site" / "work", repo_root=self.tmp / "site")
        with self.assertRaises(SystemExit):
            coldread.export(repo, base, head, coldread.ROOT / "contributions" / "x")

    def test_export_rejects_an_unknown_commit(self):
        repo, base, _ = self.module()
        with self.assertRaises(SystemExit):
            coldread.export(repo, base, "0" * 40, self.tmp / "work", repo_root=self.tmp / "elsewhere")

    # ---- reference cache

    def site(self, lock_extra=""):
        site = self.tmp / "site"
        (site / "web/core/lib").mkdir(parents=True)
        (site / "web/core/lib/Drupal.php").write_text("<?php class Drupal {}\n")
        (site / "web/core/node_modules/x").mkdir(parents=True)
        dep = site / "web/modules/contrib/dep"
        locked = make_repo(dep, {"dep.info.yml": "name: Dep\n", "v.txt": "locked\n"})
        commit(dep, {"v.txt": "later\n"}, "later")
        (site / "web/modules/contrib/dist").mkdir()
        (site / "web/modules/contrib/dist/dist.info.yml").write_text("name: Dist\n")
        (site / "composer.lock").write_text(json.dumps({"packages": [{"name": "drupal/dep", "source": {"reference": locked}}], "x": lock_extra}))
        return site

    def test_reference_holds_core_and_git_clones_at_locked_commits(self):
        site, cache = self.site(), self.tmp / "cache"
        ref = coldread.reference(site, cache)
        self.assertTrue((ref / ".complete").exists())
        self.assertTrue((ref / "core/lib/Drupal.php").exists())
        self.assertFalse((ref / "core/node_modules").exists())
        self.assertEqual("locked\n", (ref / "modules/dep/v.txt").read_text())
        self.assertFalse((ref / "modules/dep/.git").exists())
        self.assertFalse((ref / "modules/dist").exists())

    def test_reference_is_reused_then_replaced_when_the_lock_changes(self):
        site, cache = self.site(), self.tmp / "cache"
        first = coldread.reference(site, cache)
        (first / "marker").write_text("kept")
        self.assertEqual(first, coldread.reference(site, cache))
        self.assertTrue((first / "marker").exists())
        (cache / "claude-version").write_text("1\n")
        lock = json.loads((site / "composer.lock").read_text())
        lock["x"] = "changed"
        (site / "composer.lock").write_text(json.dumps(lock))
        second = coldread.reference(site, cache)
        self.assertNotEqual(first, second)
        self.assertFalse(first.exists())
        self.assertTrue((cache / "claude-version").exists())

    def test_reference_keeps_the_copy_a_parallel_run_finished_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, cache = Path(tmp) / "site", Path(tmp) / "cache"
            (site / "web/core").mkdir(parents=True)
            (site / "composer.lock").write_text('{"packages": []}')
            make_repo(site / "web/modules/contrib/m", {"m.module": "x"})
            target = cache / hashlib.sha256((site / "composer.lock").read_bytes()).hexdigest()[:16]

            def other_run_wins(*_):
                target.mkdir()
                (target / "in-use").write_text("x")
                (target / ".complete").write_text("x")
            with unittest.mock.patch.object(coldread, "archive", other_run_wins):
                self.assertEqual(coldread.reference(site, cache), target)
            self.assertTrue((target / "in-use").exists())
            self.assertEqual([p.name for p in cache.iterdir()], [target.name])

    def test_incomplete_reference_is_rebuilt(self):
        site, cache = self.site(), self.tmp / "cache"
        ref = coldread.reference(site, cache)
        (ref / ".complete").unlink()
        (ref / "core/lib/Drupal.php").unlink()
        self.assertTrue((coldread.reference(site, cache) / "core/lib/Drupal.php").exists())

    # ---- housekeeping

    def test_sweep_removes_only_stale_exports(self):
        old, new, other = self.tmp / "coldread-old-1", self.tmp / "coldread-new-2", self.tmp / "unrelated"
        for d in (old, new, other):
            d.mkdir()
        past = time.time() - coldread.STALE_SECONDS - 60
        os.utime(old, (past, past))
        os.utime(other, (past, past))
        self.assertEqual(["coldread-old-1"], coldread.sweep(self.tmp))
        self.assertFalse(old.exists())
        self.assertTrue(new.exists() and other.exists())

    def test_canary_is_needed_until_it_passed_on_this_version(self):
        cache = self.tmp / "cache"
        cache.mkdir()
        self.assertTrue(coldread.needs_canary(cache, "2.1.295"))
        (cache / "claude-version").write_text("2.1.295\n")
        self.assertFalse(coldread.needs_canary(cache, "2.1.295"))
        self.assertTrue(coldread.needs_canary(cache, "2.1.296"))
        self.assertTrue(coldread.needs_canary(cache, None))

    # ---- prompt and command

    def test_prompt_fills_every_placeholder_and_keeps_quotes(self):
        text = coldread.prompt_for("tool", 'Derive "keyed" sequences as maps, not lists', "/ref")
        self.assertIn("`tool`", text)
        self.assertIn('Merge request title: Derive "keyed" sequences as maps, not lists', text)
        self.assertIn("/ref/core", text)
        for left in ("{MODULE}", "{TITLE}", "{REF}"):
            self.assertNotIn(left, text)
        self.assertIn('{"findings": [', text)

    def test_command_is_read_only_isolated_and_names_no_allowed_tools(self):
        cmd = coldread.command("p", coldread.MODEL, "/ref", budget=12)
        for flag in ("--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, cmd)
        self.assertEqual("Read,Glob,Grep", cmd[cmd.index("--tools") + 1])
        self.assertEqual("dontAsk", cmd[cmd.index("--permission-mode") + 1])
        self.assertEqual("/ref", cmd[cmd.index("--add-dir") + 1])
        self.assertEqual("high", cmd[cmd.index("--effort") + 1])
        self.assertNotIn("--allowedTools", cmd)

    def test_child_environment_carries_nothing_from_the_session(self):
        os.environ["CLAUDE_CODE_EFFORT_LEVEL"] = "low"
        self.addCleanup(lambda: os.environ.pop("CLAUDE_CODE_EFFORT_LEVEL", None))
        self.assertLessEqual(set(coldread.child_env()), {"HOME", "PATH", "USER", "LOGNAME", "TMPDIR", "LANG", "SHELL", "TERM"})

    # ---- stream parsing and gates

    def judged(self, text, cwd="/w/mr", ref="/c/ref", error=None, model=coldread.MODEL):
        run = coldread.parse_stream(text)
        run["error"] = error
        return coldread.judge(run, model, cwd, ref), run

    def test_ok_run_returns_findings(self):
        (status, findings), run = self.judged(stream(
            assistant(tool="Read", inp={"file_path": "src/A.php"}), tool_result("t1", "1\t<?php"),
            assistant(tool="Grep", inp={"pattern": "x", "path": "/c/ref/core"}, tid="t2"), tool_result("t2", "none"),
            result(FINDINGS)))
        self.assertEqual("ok", status)
        self.assertEqual("t", findings[0]["title"])
        self.assertEqual({"claude-opus-5-6": 2}, run["models"])
        self.assertEqual(("sid-1", 7, 1.5), (run["session"], run["turns"], run["cost"]))

    def test_answered_read_outside_the_trees_is_a_leak(self):
        (status, _), _ = self.judged(stream(
            assistant(tool="Read", inp={"file_path": "/Users/x/Sites/site/contributions/issues/1/LEDGER.md"}), tool_result("t1", "secret"),
            result(FINDINGS)))
        self.assertTrue(status.startswith("invalid:leak /Users/x/Sites/site/contributions"))

    def test_refused_call_outside_the_trees_is_recorded_not_failed(self):
        (status, _), run = self.judged(stream(
            assistant(tool="Grep", inp={"pattern": "x", "path": "/w"}),
            tool_result("t1", "Permission to use Grep has been denied because Claude Code is running in don't ask mode.", error=True),
            result(FINDINGS)))
        self.assertEqual("ok", status)
        self.assertEqual(([], ["/w"], []), coldread.outside(run["trace"], "/w/mr", "/c/ref", run["session"]))
        self.assertEqual(1, run["tool_errors"])

    def test_failed_call_that_was_not_a_permission_refusal_still_fails_the_gate(self):
        (status, _), _ = self.judged(stream(
            assistant(tool="Write", inp={"file_path": "/elsewhere/findings.json", "content": "x"}),
            tool_result("t1", "<tool_use_error>Error: No such tool available: Write.</tool_use_error>", error=True),
            result(FINDINGS)))
        self.assertTrue(status.startswith("invalid:leak"))

    def test_another_model_in_the_replies_invalidates_the_run(self):
        (status, _), _ = self.judged(stream(assistant(), assistant(model="claude-opus-4-8"), result(FINDINGS)))
        self.assertEqual("invalid:model claude-opus-5-6,claude-opus-4-8", status)

    def test_no_reply_at_all_is_a_model_failure(self):
        (status, _), _ = self.judged(stream(result("", error=True)), error="exit 1: OAuth session expired")
        self.assertEqual("invalid:model none (exit 1: OAuth session expired)", status)

    def test_synthetic_reply_keeps_the_cli_message(self):
        (status, _), _ = self.judged(stream(
            assistant(model="<synthetic>"),
            result("Failed to authenticate: OAuth session expired and could not be refreshed", error=True)))
        self.assertEqual("invalid:model none (Failed to authenticate: OAuth session expired and could not be refreshed)", status)

    def test_timeout_limit_and_budget_have_their_own_status(self):
        self.assertEqual("timeout", self.judged(stream(assistant()), error="timeout after 2700s")[0][0])
        self.assertEqual("limit", self.judged(stream(assistant(), result("You have hit your usage limit", error=True)))[0][0])
        self.assertEqual("invalid:budget", self.judged(stream(assistant(), result("", error=True, subtype="error_max_budget_usd")))[0][0])

    def test_wrong_shaped_answers_are_not_findings(self):
        for text in ("no block here", '```json\n[{"title": "bare array"}]\n```', '```json\n{"findings": "none"}\n```',
                     FINDINGS + '\nand an example:\n```json\n{"changed": ["2026-08-01"]}\n```'):
            self.assertEqual("invalid:no-findings-block", self.judged(stream(assistant(), result(text)))[0][0], text)
        self.assertEqual([], coldread.parse_findings('```json\n{"findings": []}\n```'))

    def test_run_and_canary_refuse_inside_an_eval_sandbox(self):
        os.environ["EVAL_DDEV_DIR"] = "/x/evals/fixtures/smoke/ddev"
        self.addCleanup(lambda: os.environ.pop("EVAL_DDEV_DIR", None))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(3, coldread.main(["canary"]))
            self.assertEqual(3, coldread.main(["run", "--module-path", str(self.tmp), "--base", "a", "--head", "b", "--title", "t", "--tier", "small", "--out", str(self.tmp / "out")]))
        self.assertIn("disabled in eval sandboxes", out.getvalue())
        self.assertFalse((self.tmp / "out").exists())

    def test_tier_selects_the_model_that_runs_and_is_checked(self):
        module = self.tmp / "example"
        base = make_repo(module, {"a.php": "1\n"})
        head = commit(module, {"a.php": "2\n"}, "change")
        saved = []
        for tier, model in (("small", "claude-sonnet-5-6"), ("medium", "claude-opus-5-6"), ("full", "claude-opus-5-6")):
            run = {"models": {model: 1}, "turns": 1, "seconds": 1, "cost": 0, "trace": []}
            with unittest.mock.patch.multiple(
                    coldread, reference=lambda: self.tmp, needs_canary=lambda *_: False, claude_version=lambda: "1",
                    launch=unittest.mock.Mock(return_value=run), judge=unittest.mock.Mock(return_value=("ok", []))), \
                    unittest.mock.patch.object(coldread.evidence, "reviewer_path", lambda p: p), \
                    unittest.mock.patch.object(coldread.evidence, "save_review", lambda _, rec: saved.append(rec) or {"status": "ok", "claims": 0, "served": [model]}), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(0, coldread.main(["run", "--module-path", str(module), "--base", base, "--head", head, "--title", "t",
                                                   "--tier", tier, "--out", str(self.tmp / "out")]))
                cmd = coldread.launch.call_args.args[0]
                self.assertEqual((model, model), (cmd[cmd.index("--model") + 1], coldread.judge.call_args.args[1]))
            self.assertEqual((tier, model), (saved[-1]["tier"], saved[-1]["model"]))

    def test_run_needs_a_tier(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            coldread.main(["run", "--module-path", "x", "--base", "a", "--head", "b", "--title", "t", "--out", "o"])
        self.assertIn("--tier", err.getvalue())

    def test_selftest_passes(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(coldread.selftest())
        self.assertIn("SELFTEST PASS", out.getvalue())

    def test_brief_has_the_placeholders_and_the_answer_shape(self):
        text = coldread.BRIEF.read_text()
        for needle in ("{MODULE}", "{TITLE}", "{REF}", ".mr/MR.diff", "at most 15 findings", '{"findings": ['):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
