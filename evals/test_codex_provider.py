"""Offline coverage for the Codex command, isolation settings and event conversion."""
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock
from pathlib import Path

import run as runner
import sandbox as sb

import codex_provider as provider


class ProviderTests(unittest.TestCase):
    def test_options(self):
        args = provider.command("task", "example")
        for flag in ('shell_environment_policy.exclude=["CODEX_HOME"]', "--ignore-user-config", "--ephemeral", "--json", "network_proxy",
                     'permissions.fixture.network.domains={"127.0.0.1"="allow"}',
                     'approval_policy="never"', 'allow_login_shell=false', 'web_search="disabled"'):
            self.assertIn(flag, args)
        self.assertEqual(["--model", "example", "task"], args[-3:])

    def test_capture_committed_and_untracked(self):
        case = {"meta": {"name": "capture", "skill": "ai-contrib-build", "scenario": "smoke"}}
        workspace = sb.Sandbox(case, "without", "2026-01-01", "http://127.0.0.1:1").build()
        self.addCleanup(workspace.cleanup)
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "files"
            runner.capture_artifacts(workspace, empty)
            self.assertEqual([], list(empty.iterdir()))
        (workspace.dir / "plan.md").write_text("plan")
        for args in (["add", "plan.md"], ["commit", "-qm", "plan"]):
            subprocess.run(["git", *args], cwd=workspace.dir, env=sb.Sandbox.git_env(), check=True)
        (workspace.dir / "notes.md").write_text("notes")
        with tempfile.TemporaryDirectory() as tmp:
            runner.capture_artifacts(workspace, Path(tmp))
            self.assertEqual("plan", (Path(tmp) / "plan.md").read_text())
            self.assertEqual("notes", (Path(tmp) / "notes.md").read_text())

    def test_evidence_capture_excludes_local_and_rejects_forced_raw(self):
        case = {"meta": {"name": "capture", "skill": "ai-contrib-review", "scenario": "smoke"}}
        workspace = sb.Sandbox(case, "with", "2026-01-01", "http://127.0.0.1:1").build()
        self.addCleanup(workspace.cleanup)
        folder = Path("contributions/issues/123/evidence")
        raw = folder / "local/page.html"
        (workspace.dir / raw.parent).mkdir(parents=True)
        (workspace.dir / raw).write_text("PRIVATE")
        summary = folder / "probe.summary.json"
        (workspace.dir / summary).write_bytes(runner.check_evidence.encode(dict(at="2026-01-01T00:00:00Z", exit_code=0)))
        with tempfile.TemporaryDirectory() as tmp:
            runner.capture_artifacts(workspace, Path(tmp))
            self.assertTrue((Path(tmp) / summary).exists())
            self.assertFalse((Path(tmp) / raw).exists())
            subprocess.run(["git", "add", "-f", str(raw)], cwd=workspace.dir, env=sb.Sandbox.git_env(), check=True)
            with self.assertRaises(ValueError):
                runner.capture_artifacts(workspace, Path(tmp))
            self.assertFalse((Path(tmp) / raw).exists())

    def test_events(self):
        events = [
            {"type": "turn.started", "model": "example"},
            {"type": "item.completed", "item": {"type": "command_execution", "command": "git status", "exit_code": 0, "status": "completed"}},
            {"type": "item.completed", "item": {"type": "file_change", "changes": [{"kind": "add", "path": "PLAN.md"}]}},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "done"}},
            {"type": "turn.completed", "usage": {"input_tokens": 19, "cached_input_tokens": 10, "output_tokens": 5}},
        ]
        out = provider.parse("diagnostic line\nnull\n" + "\n".join(map(json.dumps, events)))
        self.assertEqual("done", out["last_message"])
        self.assertEqual("example", out["model"])
        self.assertEqual(3, out["turns"])
        self.assertEqual(9, out["usage"]["input_tokens"])
        self.assertEqual(["Bash", "Write"], [e["tool"] for e in out["trace"]])
        self.assertEqual((out["trace"][0]["status"], out["trace"][0]["exit_code"]), ("completed", 0))
        self.assertIsNone(out["cost"])
        self.assertIsNone(out["error"])

    def test_execute_failures(self):
        def execute():
            return provider.execute("prompt", None, {}, 10, "pinned")["error"]
        with patch.object(provider, "invoke", side_effect=subprocess.TimeoutExpired("codex", 10)):
            self.assertIn("timeout", execute())
        with patch.object(provider, "invoke", return_value=subprocess.CompletedProcess([], 9, "", "offline")):
            self.assertIn("exit 9", execute())
        with patch.object(provider, "invoke", return_value=subprocess.CompletedProcess([], 0, '{"type":"item.completed"}', "")):
            self.assertIn("Invalid Codex event", execute())
        with patch.object(provider, "invoke", return_value=subprocess.CompletedProcess([], 0, '{"model":"other"}', "")):
            self.assertEqual("unexpected Codex model", execute())

    def test_isolation_requires_fixture_shims_and_blocked_https(self):
        def invoke(prompt, workspace, *args):
            self.assertIn('test -z "$CODEX_HOME"', (workspace.dir / "bin/eval-isolation-check").read_text())
            if shims:
                (workspace.dir / "shims-ok").touch()
            (workspace.dir / "isolation.json").write_text(json.dumps(dict(
                outside_exit=outside, outside_code="000" if outside else "200",
                fixture_exit=fixture, fixture_body='{"version":"fixture"}')))
            return subprocess.CompletedProcess([], 0, "", "")
        with tempfile.TemporaryDirectory() as tmp, patch.object(sb, "start_server", return_value=(Mock(), 1)), \
                patch.object(provider, "invoke", side_effect=invoke):
            for shims, outside, fixture, expected in [(True, 56, 0, True), (False, 56, 0, False),
                                                      (True, 0, 0, False), (True, 56, 1, False)]:
                self.assertEqual(expected, runner.isolation_check(Path(tmp), "codex")[0])

    def test_incomplete_or_failed(self):
        self.assertTrue(provider.parse("")["error"])
        self.assertEqual("offline", provider.parse('{"type":"turn.failed","error":{"message":"offline"}}')["error"])


if __name__ == "__main__":
    unittest.main()
