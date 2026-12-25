"""Offline cross-client contracts. Git tests use disposable local remotes."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import claude_review as adapter
import codex_push_gate as gate
import codex_runlog as codex
import contrib
import reviewers
import runlog

ROOT = reviewers.ROOT


class DriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "REVIEWERS.md").write_bytes((ROOT / "REVIEWERS.md").read_bytes())

    def roster(self, driver, available, root=None):
        return reviewers.resolve(reviewers.load(root or self.root, driver), set(available.split(",")), driver)

    def test_legacy_roles(self):
        for driver, final, second in [(None, "opus", "fable"), ("fable", "opus", "fable"), ("opus", "fable", "opus")]:
            out, errors = self.roster(driver, "codex,opus,fable,agents,client,local")
            self.assertEqual([], errors)
            for role in ("secondary", "plan-review", "confirmation", "plan-vs-diff"):
                self.assertEqual("codex", out[role]["id"])
            self.assertEqual(final, out["final-adversarial"]["id"])
            self.assertEqual(second, out["second-audit"]["id"])
            self.assertEqual("opus", out["cold-read"]["id"])

    def test_cli_without_codex(self):
        result = subprocess.run([str(ROOT / "scripts/contrib/reviewers.sh"), "--root", str(self.root),
                                 "--available", "fable,opus,agents,client", "--json"], capture_output=True, text=True)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], json.loads(result.stdout)["unresolved"])

    def test_inverse(self):
        for available, reviewer, final, second in [
            ("opus,fable,codex", "opus", "fable", "codex"),
            ("opus", "opus", "opus", "none"),
            ("fable", "fable", "fable", "none"),
        ]:
            out, errors = self.roster("codex", available)
            self.assertFalse(errors)
            for role in ("secondary", "plan-review", "confirmation", "plan-vs-diff"):
                self.assertEqual(reviewer, out[role]["id"])
            self.assertEqual(final, out["final-adversarial"]["id"])
            self.assertEqual(second, out["second-audit"]["id"])
            self.assertEqual("secondary", out["confirmation"]["via"])
            self.assertEqual("opus" if "opus" in available else "none", out["cold-read"]["id"])

    def test_absent_and_local_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "REVIEWERS.md").write_text((ROOT / "REVIEWERS.md").read_text())
            (root / "REVIEWERS.local.md").write_text("| secondary | local | 1. codex · 2. Fable | refute |\n")
            for ids, expected in [("codex,client,local,agents", None), ("codex,opus,fable", "fable")]:
                out, errors = self.roster("codex", ids, root)
                self.assertEqual(expected, out["secondary"]["id"])
                self.assertEqual(expected, out["confirmation"]["id"])
                self.assertEqual(expected is None, "secondary" in errors)
        r = subprocess.run([str(ROOT / "scripts/contrib/reviewers.sh"), "--root", str(self.root), "--driver", "codex", "--json"],
                           capture_output=True, text=True)
        self.assertEqual(1, r.returncode)
        self.assertEqual([], json.loads(r.stdout)["available"])

    @unittest.skipUnless(os.getenv("CHECK_SKILL_SYNC") == "1", "opt-in check of local Composer output")
    def test_skill_sync(self):
        copies = ROOT / ".agents/skills"
        self.assertTrue(copies.is_dir())
        for skill in (ROOT / ".claude/skills").glob("ai-*"):
            def files(directory):
                return {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*") if p.is_file()}
            self.assertEqual(files(skill), files(copies / skill.name), "Run ddev composer drupal-ai skills-sync")

    def test_hooks_only_simulate_inputs(self):
        # Never depend on the developer's or CI checkout's actual origin.
        owned = "git@github.com:example/sample.git"
        other = "https://github.com/another-owner/sample.git"
        module = self.root / "a module"
        clean = dict(PATH=os.environ["PATH"], HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1",
                     GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file", CLAUDE_PROJECT_DIR=str(ROOT))

        def git(where, *args):
            subprocess.run(["git", "-C", str(where), *args], env=clean, check=True, capture_output=True)

        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "-c", "user.name=Test", "-c", "user.email=test@example.org",
            "commit", "--allow-empty", "--no-gpg-sign", "-qm", "seed")
        git(self.root, "init", "-q", str(module))
        git(module, "remote", "add", "origin", "https://git.drupalcode.org/project/tool.git")
        git(self.root, "remote", "add", "origin", owned)
        git(self.root, "remote", "add", "fork", other)
        git(self.root, "remote", "add", "mixed", owned)
        git(self.root, "remote", "set-url", "--add", "--push", "mixed", owned)
        git(self.root, "remote", "set-url", "--add", "--push", "mixed", other)
        git(self.root, "remote", "add", "personal", other)
        git(self.root, "remote", "set-url", "--push", "personal", owned)
        git(self.root, "remote", "add", "redirect", "https://github.com/example/redirect.git")
        git(self.root, "config", "url.https://example.org/.pushInsteadOf", "https://github.com/example/redirect")

        def check(command, code, **kwargs):
            for file in (".claude/settings.json", ".codex/hooks.json"):
                hooks = json.loads((ROOT / file).read_text())["hooks"]
                self.assertRegex("Bash", hooks["PreToolUse"][0]["matcher"])
                cmd = hooks["PreToolUse"][0]["hooks"][0]["command"]
                event = {"cwd": str(self.root), "tool_name": "Bash", "tool_input": {"command": command, **kwargs}}
                result = subprocess.run(["bash", "-c", cmd], cwd=ROOT / "scripts", input=json.dumps(event),
                                        env=clean, capture_output=True, text=True)
                self.assertEqual(code, result.returncode, (file, command, result.stderr))

        for command in ["git status", ["git", "status"], "echo 'git push origin x'"]:
            check(command, 0)
        for command in ["git push origin main", "git push", "git push -u personal HEAD:feature",
                        ["git", "push", "origin", "main"], ["bash", "-lc", "git push origin x"],
                        "/bin/zsh -c 'git push origin main'", "git -C . push --tags origin",
                        "git push https://github.com/example/another-repo.git main",
                        "git push ssh://git@github.com/example/another.git",
                        "git push " + owned]:
            check(command, 2)
        for command in ["git push fork main", "git push mixed main", "git push redirect main",
                        "git push https://github.com/example/redirect.git",
                        ["git", "push", "fork", "main"], ["bash", "-lc", "git push fork x"],
                        "/bin/zsh -c 'git push --dry-run /dev/null HEAD'", "git push unknown HEAD",
                        "git -C 'a module' push origin main", "git push origin && git push fork",
                        "git -c remote.origin.url=other push origin main", "git push --no-verify origin",
                        "git push origin --no-verify", "git push $REMOTE main", "git push --repo=fork",
                        "git push https://github.com/example-old/test.git",
                        "git push https://github.com.evil.example/example/test.git",
                        "git push https://github.com/example/../other/test.git",
                        "git push git@github.com:another/example.git"]:
            check(command, 2)
        check("git push origin main", 2, workdir=str(module))
        check("git push origin main", 2, cwd="a module")
        git(self.root, "config", "remote.pushDefault", "fork")
        check("git push", 2)
        git(self.root, "config", "branch.main.pushRemote", "personal")
        check("git push", 2)
        git(self.root, "remote", "set-url", "--push", "origin", other)
        check("git push origin main", 2)

    def test_codex_push_rule(self):
        rules = ROOT / ".codex/rules/push-gate.rules"
        self.assertTrue(rules.is_file())
        if not shutil.which("codex"):
            self.skipTest("Codex CLI unavailable for execpolicy check")
        for args, decision in [(["push", "origin", "main"], "forbidden"), (["push", "--no-verify"], "forbidden"),
                               (["fetch", "origin"], None)]:
            result = subprocess.run(
                ["codex", "execpolicy", "check", "--rules", str(rules), "--", "git", *args],
                text=True, capture_output=True, check=True)
            self.assertEqual(decision, json.loads(result.stdout).get("decision"))

    def test_git_push_gate(self):
        root = self.root.resolve()
        module = root / "web/modules/contrib/example"
        sink = root / "sink.git"
        clean = dict(PATH=os.environ["PATH"], HOME=str(root), GIT_CONFIG_NOSYSTEM="1",
                     GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file")
        with patch.dict(os.environ, clean, clear=True):
            def git(repo, *args, check=True, **markers):
                return subprocess.run(["git", "-C", str(repo), *args], check=check, text=True,
                                      capture_output=True, env=dict(os.environ, **markers))

            git(root, "init", "-q", "-b", "main")
            git(root, "init", "-q", "--bare", str(sink))
            git(root, "init", "-q", "-b", "main", str(module))
            self.assertEqual([root, module], list(gate.repositories(root)))
            with self.assertRaisesRegex(ValueError, "missing"):
                gate.guard(root)
            for repo in gate.repositories(root):
                gate.guard(repo, install=True)
                gate.guard(repo, install=True)
                gate.guard(repo)
            hook = root / ".git/hooks/pre-push"
            hook.write_bytes(b"old managed hook\n")
            with patch.object(gate, "LEGACY_SHA256", hashlib.sha256(hook.read_bytes()).hexdigest()):
                with self.assertRaisesRegex(ValueError, "outdated"):
                    gate.guard(root)
                gate.guard(root, install=True)
                self.assertEqual(gate.HOOK.read_bytes(), hook.read_bytes())
            for url, ok in [("https://github.com/example/repo", False),
                            ("ssh://git@github.com:22/example/repo.git", False),
                            ("git@github.com:example/repo.git", False),
                            ("https://github.com/example/..", False),
                            ("https://github.com/example/repo\nother", False),
                            ("https://git.drupalcode.org/example/repo.git", False),
                            ("https://github.com/example1/repo", False)]:
                result = git(module, "hook", "run", "pre-push", "--", "origin", url,
                             check=False, CODEX_THREAD_ID="test")
                self.assertEqual(ok, result.returncode == 0, url)
            git(module, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                "commit", "--allow-empty", "--no-gpg-sign", "-qm", "seed")
            git(module, "remote", "add", "origin", str(sink))
            for marker in ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_TOOL_CALL_ID"):
                with self.subTest(marker=marker):
                    result = git(module, "push", "origin", "main", check=False, **{marker: "test"})
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn("push-gate (Git)", result.stderr)
                    self.assertEqual("", git(sink, "for-each-ref").stdout)
            # Claude's own PreToolUse gate remains responsible for Claude calls.
            git(module, "hook", "run", "pre-push", "--", "origin", str(sink), CLAUDECODE="1")
            git(module, "push", "origin", "main")
            self.assertEqual(git(module, "rev-parse", "HEAD").stdout,
                             git(sink, "rev-parse", "refs/heads/main").stdout)

            hook = root / ".git/hooks/pre-push"
            hook.write_text("#!/bin/sh\nexit 0\n")
            with self.assertRaisesRegex(ValueError, "existing"):
                gate.guard(root, install=True)
            self.assertEqual("#!/bin/sh\nexit 0\n", hook.read_text())
            git(root, "config", "core.hooksPath", str(root / "custom"))
            with self.assertRaisesRegex(ValueError, "custom"):
                gate.guard(root, install=True)
            self.assertFalse((root / "custom").exists())

    def test_codex_stop_contract(self):
        hooks = json.loads((ROOT / ".codex/hooks.json").read_text())["hooks"]
        self.assertIn("CONTRIB_HOOK_CLIENT=codex", hooks["Stop"][0]["hooks"][1]["command"])
        event = {"turn_id": "a", "model": "example", "transcript_path": "record.jsonl"}
        with patch.object(runlog, "DATA", ROOT), patch("sys.argv", ["codex_runlog.py", "--hook"]), patch.object(codex, "extract") as extract:
            with patch("sys.stdin", io.StringIO(json.dumps(event))), contextlib.redirect_stdout(io.StringIO()) as out:
                codex.main()
            self.assertEqual({}, json.loads(out.getvalue()))
            extract.assert_called_once_with(Path("record.jsonl"), active="a", model="example")
            with patch("sys.stdin", io.StringIO("broken")), contextlib.redirect_stdout(io.StringIO()) as out:
                codex.main()
            self.assertIn("systemMessage", json.loads(out.getvalue()))

    def test_reminders_do_not_suppress_other_client(self):
        from types import SimpleNamespace
        args = SimpleNamespace(hook=True, since="2026-01-01")
        with patch.multiple(contrib, CACHE=self.root, TIMEOUT=1, allowlist=lambda: [], username=lambda: "test",
                            harvest=lambda *_: ([1], [])):
            for client, expected in (("codex", True), ("", True), ("codex", False), ("", False)):
                with patch.dict(os.environ, CONTRIB_HOOK_CLIENT=client), contextlib.redirect_stdout(io.StringIO()) as out:
                    contrib.cmd_harvest(args)
                if expected:
                    self.assertIn("systemMessage", json.loads(out.getvalue()))
                else:
                    self.assertFalse(out.getvalue())
            self.assertTrue((self.root / "hook-last-run").exists())
            self.assertTrue((self.root / "hook-last-run-codex").exists())

    def test_required_read_needs_matching_success(self):
        call = dict(type="tool_use", id="1", name="Read", input={"file_path": ".mr/MR.diff"})
        assistant = dict(type="assistant", message=dict(model=adapter.cr.MODEL, content=[call]))
        result = dict(type="result", result='```json\n{"findings":[]}\n```')
        for tool_id, error, status in [("1", True, "invalid:missing-read"), ("2", False, "invalid:missing-read"),
                                       ("1", False, "ok")]:
            block = dict(type="tool_result", tool_use_id=tool_id, is_error=error, content="file too large" if error else "diff")
            user = dict(type="user", message=dict(content=[block]))
            run = adapter.cr.parse_stream("\n".join(map(json.dumps, [assistant, user, result])))
            self.assertEqual(status, adapter.validate(run, adapter.cr.MODEL, self.root, self.root, "review-diff")[0])

    def test_export_failure_reports_remedy(self):
        with patch.object(adapter, "review", side_effect=SystemExit("fetch the MR head first")), \
                contextlib.redirect_stdout(io.StringIO()) as out, patch.dict(os.environ, EVAL_DDEV_DIR=""):
            self.assertEqual(1, adapter.main(["review-diff", "--module-path", ".", "--base", "a"*40, "--head", "b"*40]))
        self.assertEqual("fetch the MR head first", json.loads(out.getvalue())["detail"])

    def test_client_tables_and_helpers(self):
        for raw in ('{"cmd":"scripts/contrib/hours.sh"}', "bash '/path/scripts/contrib/hours.sh'", "./scripts/contrib/hours.sh;"):
            self.assertEqual(["hours"], codex.HELPER.findall(raw))
        self.assertFalse(codex.HELPER.findall("scripts/contrib/hours.sh.bak"))
        item = dict(item="1234567", items_touched={"1234567": 1}, session="claude1", models={"opus": 5},
                    started="2026-01-13T00:00:00Z", subagents=[], tokens_by_model={}, fallbacks=0,
                    cost_usd_nominal=2.5, skill="ai-contrib-review", turns=2, tool_calls={})
        folder = self.root / "2026-sprint-01/items"
        folder.mkdir(parents=True)
        (folder / "a.json").write_text(json.dumps(item))
        self.assertNotIn("client", runlog.drivers(1, self.root))
        self.assertNotIn("client", runlog.by_item([item]))
        other = dict(item, client="codex", session="codex1", models={"gpt": 1}, cost_usd_nominal=None)
        for name in ("b", "c"):
            (folder / (name + ".json")).write_text(json.dumps(other))
        for table in (runlog.drivers(1, self.root), runlog.by_item([item, other])):
            header, claude, gpt = [row.split("\t") for row in table.splitlines()]
            self.assertEqual(["client", "claude", "codex"], [header[-1], claude[-1], gpt[-1]])
            self.assertEqual("2.50", claude[header.index("cost_usd")])
            self.assertEqual("-", gpt[header.index("cost_usd")])
            if "sessions" in header:
                self.assertEqual("1", gpt[header.index("sessions")])
        hours = dict(other, skill="ai-sprint-hours", items_touched={})
        self.assertIn("ai-sprint-hours", runlog.by_item([hours]))

    def test_adapter_rejects_invalid_runs(self):
        run = dict(models={adapter.cr.MODEL: 1}, trace=[dict(tool="Read", input={"file_path": ".mr/MR.diff"}, denied=False, succeeded=True)],
                   last='```json\n{"findings":[]}\n```')
        def verdict(**kw):
            return adapter.validate(dict(run, **kw), adapter.cr.MODEL, "/tmp/head", "/tmp/ref", "review-diff")[0]
        self.assertEqual("ok", verdict())
        self.assertEqual("timeout", verdict(error="timeout after 1s"))
        self.assertEqual("invalid:model", verdict(models={"other": 1}))
        self.assertEqual("invalid:leak", verdict(trace=[dict(tool="Read", input={"file_path": "/outside"})]))
        self.assertEqual("invalid:fields", verdict(last='```json\n{"findings":[{"claim":"no command"}]}\n```'))
        self.assertNotEqual("ok", verdict(last="no JSON"))
        self.assertNotEqual("ok", verdict(trace=[]))
        self.assertNotEqual("ok", verdict(trace=[dict(tool="Bash", input={})]))

    def test_context_required_and_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            def export(repo, base, head, work):
                target = Path(work) / "mr"
                (target / ".mr").mkdir(parents=True)
                (target / ".mr/MR.diff").write_text("diff")
                (target / "outside").symlink_to(root)
                return target

            def launch(cmd, cwd, timeout, log_path):
                self.assertIn("--safe-mode", cmd)
                self.assertIn("--no-session-persistence", cmd)
                self.assertIn("Read,Glob,Grep", cmd)
                self.assertFalse((cwd / "outside").exists())
                self.assertEqual("plan", (cwd / ".mr/input/00-plan.md").read_text())
                calls.append(cwd)
                files = [".mr/MR.diff"] if len(calls) == 1 else [".mr/MR.diff", ".mr/input/00-plan.md"]
                return dict(models={adapter.cr.MODEL: 1}, turns=2, seconds=1, cost=0.01,
                            trace=[dict(tool="Read", input={"file_path": f}, succeeded=True) for f in files],
                            last='```json\n{"findings":[]}\n```')

            doc = root / "plan.md"
            doc.write_text("plan")
            args = ["plan-review", "--context", str(doc), "--module-path", ".", "--base", "a"*40, "--head", "b"*40]
            with patch.object(adapter, "logged_in", return_value=True), patch.multiple(
                adapter.cr, claude_version=lambda: "test", reference=lambda: root, needs_canary=lambda *_: False,
                export=export, launch=launch
            ), contextlib.redirect_stdout(io.StringIO()):
                for status, code in [("invalid:missing-read", 1), ("ok", 0)]:
                    dst = root / (status + ".json")
                    self.assertEqual(code, adapter.main(args + ["--out", str(dst)]))
                    self.assertEqual(status, json.loads(dst.read_text())["status"])
            self.assertTrue(all(not cwd.exists() for cwd in calls))

    def test_login_failure_and_eval_never_launch(self):
        with patch.object(adapter.cr, "launch") as launch, patch.object(adapter, "logged_in", return_value=False):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                with patch.dict(os.environ, {"EVAL_DDEV_DIR": ""}):
                    self.assertEqual(1, adapter.main(["review-diff", "--module-path", ".", "--base", "a"*40, "--head", "b"*40]))
                self.assertEqual("unavailable:login", json.loads(out.getvalue())["status"])
                with patch.dict(os.environ, {"EVAL_DDEV_DIR": "fixture"}):
                    self.assertEqual(3, adapter.main(["check"]))
            launch.assert_not_called()

    def test_receipt_summary_excludes_failed_reviewers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "contributions/issues/1000001/evidence"
            folder.mkdir(parents=True)
            for status in ("ok", "timeout"):
                data = dict(role="plan-review", status=status, at="2026-01-13T00:00:00Z", head="b"*40,
                            served={"claude-example": 1}, findings=[{"claim": "private"}])
                (folder / (status + ".json")).write_text(json.dumps(data))
            report = codex.reviewers(1, root)
            self.assertEqual(1, report.count("claude-example"))
            self.assertNotIn("private", report)
            self.assertIn("timeout", report)
            self.assertNotIn("1000001", codex.reviewers(2, root))

    def test_active_model_is_scoped_to_this_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tid = "12345678-1234-1234-1234-123456789abc"
            path = root / "sessions/2026/01/01" / ("rollout-date-" + tid + ".jsonl")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"type": "session_meta", "payload": {"id": tid, "cwd": tmp}}) +
                            '\n{"type":"turn_context","payload":{"model":"actual"}}\n{partial')
            with patch.dict(os.environ, {"CODEX_HOME": tmp, "CODEX_THREAD_ID": tid, "EVAL_DDEV_DIR": ""}):
                self.assertEqual("actual", codex.current_model(root))
                self.assertIsNone(codex.current_model(root / "another"))

    def test_codex_rollout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def event(kind, **payload):
                return json.dumps(dict(timestamp="2026-01-13T00:00:00Z", type=kind, payload=payload))
            path = root / "rollout.jsonl"
            path.write_text("\n".join([
                event("session_meta", cwd=tmp),
                event("event_msg", type="task_started", turn_id="1"),
                event("turn_context", model="gpt-example", effort="high"),
                event("response_item", type="custom_tool_call", name="exec", input="cat .agents/skills/ai-contrib-review/SKILL.md"),
                event("response_item", type="function_call", name="exec_command", arguments="scripts/contrib/context.sh private contributions/issues/1234567/PLAN.md"),
                event("event_msg", type="token_count", info={"total_token_usage": {"input_tokens": 11, "cached_input_tokens": 5, "output_tokens": 4}}),
                event("event_msg", type="task_complete"),
                event("event_msg", type="task_started", turn_id="2"),
                event("response_item", type="function_call", name="exec_command", arguments="unrelated"),
                "{partial"]))
            out = root / "out"
            self.assertFalse(codex.extract(path, out, root / "other"))
            self.assertFalse(codex.extract(path, out, root, active="2"))
            for _ in range(2):
                self.assertEqual(1, len(codex.extract(path, out, root)))
            records = runlog.load_records(1, out)[1]
            self.assertEqual(1, len(records))
            self.assertNotIn("private", json.dumps(records))
            self.assertEqual(6, records[0]["tokens"]["input"])
            self.assertIn("gpt-example", runlog.drivers(1, out))
            self.assertIn("1234567", runlog.summarize(1, out, root, items=True))
            self.assertIn("client\tcodex", runlog.summarize(1, out, root))

    def test_codex_cost_and_development_turns(self):
        def rollout(root, command, last=1000, model="gpt-6.3-astra"):
            def event(kind, **payload):
                return json.dumps(dict(timestamp="2026-01-13T00:00:00Z", type=kind, payload=payload))
            usage = {"input_tokens": 1_000_000, "cached_input_tokens": 500_000, "cache_write_input_tokens": 100_000, "output_tokens": 10_000}
            path = root / "rollout.jsonl"
            path.write_text("\n".join([
                event("session_meta", cwd=str(root)), event("event_msg", type="task_started", turn_id="1"),
                event("turn_context", model=model), event("event_msg", type="user_message", message="$ai-contrib-build"),
                event("response_item", type="function_call", name="exec_command", arguments=command),
                event("event_msg", type="token_count", info={"total_token_usage": usage, "last_token_usage": {"input_tokens": last}}),
                event("event_msg", type="task_complete")]))
            return json.loads(codex.extract(path, root / "out", root)[0].read_text())
        doc = "cat contributions/issues/3500111/PLAN.md"
        for args, cost in (({}, 4.8), ({"last": 272_001}, None), ({"model": "gpt-example"}, None)):
            with tempfile.TemporaryDirectory() as tmp:
                # 400k input x $8 + 500k cached x $0.40 + 100k written x $10 + 10k output x $40, per MTok
                rec = rollout(Path(tmp), doc, **args)
                self.assertEqual((cost, 400_000, True), (rec["cost_usd_nominal"], rec["tokens"]["input"], rec["live"]))
        for command in ("python3 evals/run.py --static", "cat contributions/issues/9300301/PLAN.md"):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertFalse(rollout(Path(tmp), command)["live"])
                self.assertFalse(list(Path(tmp).rglob("items/*.json")))


if __name__ == "__main__":
    unittest.main()
