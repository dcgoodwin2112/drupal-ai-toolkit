"""Integration tests for public checkouts, private workspaces and eval isolation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import data_dir
import codex_push_gate
import runlog

sys.path.insert(0, str(data_dir.TOOLKIT / "evals"))
import sandbox as sb
sys.path.insert(0, str(sb.EVALS / "fixtures"))
import generate_sprint


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "toolkit"
        self.other = self.base / "private data"
        self.other.mkdir()
        (self.other / "contributions").mkdir()
        self.tools = self.root / "scripts/contrib"
        self.tools.mkdir(parents=True)
        for file in (data_dir.TOOLKIT / "scripts/contrib").glob("*.py"):
            shutil.copyfile(file, self.tools / file.name)
        (self.root / "contributions").mkdir()
        for name in (".gitignore", "contributions/README.md"):
            shutil.copyfile(data_dir.TOOLKIT / name, self.root / name)
        self.pointer = self.root / ".contrib-data-dir"
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.base), CONTRIB_GLAB="0",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.command("git", "init", "-q")

    def command(self, *args, code=0):
        result = subprocess.run(args, input="{}", capture_output=True, text=True, cwd=self.root, env=self.env)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout.strip()

    def script(self, name, *args, code=0):
        return self.command(sys.executable, str(self.tools / (name + ".py")), *args, code=code)

    def test_empty_checkout(self):
        self.assertEqual(self.script("runlog", "--hook"), "")
        self.assertEqual(self.script("codex_runlog", "--hook"), "{}")
        self.assertEqual(self.script("contrib", "harvest", "--hook"), "")
        default = self.root / ".contrib-data"
        self.assertEqual(self.script("data_dir"), str(default))
        self.assertFalse(default.exists())
        self.assertEqual(self.script("data_dir", "--init"), str(default))
        self.script("contrib", "harvest", "--hook")
        self.script("evidence", "capture", "42", "sample", "--", sys.executable, "-c", "print('HTTP 200')")
        self.assertTrue((default / "contributions/issues/42/evidence/sample.summary.json").is_file())
        self.assertFalse((self.root / "contributions/issues").exists())
        self.command("git", "check-ignore", ".contrib-data/contributions/issues/42/evidence/sample.summary.json")
        self.script("contrib", "hours", code=1)

    def test_pointer_override_and_missing_checkout(self):
        self.pointer.write_text("../private data\n")
        self.assertEqual(self.script("data_dir"), str(self.other))
        self.env["CONTRIB_DATA_DIR"] = "../missing"
        self.script("evidence", "local", "3500123", code=1)
        self.assertFalse((self.other / "contributions/issues").exists())
        self.assertFalse((self.root / ".contrib-data").exists())
        self.pointer.write_text("../missing\n")
        self.env["CONTRIB_DATA_DIR"] = str(self.other)
        path = self.script("evidence", "local", "3500123")
        self.assertEqual(Path(path), self.other / "contributions/issues/3500123/evidence/local")
        for value in ("", ".", "../private data\nsecond"):
            self.env["CONTRIB_DATA_DIR"] = value
            self.script("data_dir", code=1)
        del self.env["CONTRIB_DATA_DIR"]
        self.script("data_dir", "--init", code=1)
        self.assertFalse((self.base / "missing").exists())

    def test_records_git_and_transcript_paths(self):
        self.command("git", "-C", self.other, "init", "-q")
        self.pointer.write_text("../private data\n")
        with patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(list(codex_push_gate.repositories(self.root)), [self.root, self.other])
        name = "contributions/issues/3500123/PLAN.md"
        with patch.object(runlog, "ROOT", self.root), patch.object(runlog, "DATA", self.other):
            self.assertEqual(runlog.repo_relative(self.other / name, self.root), name)
            self.assertEqual(runlog.repo_relative(self.root / "README.md", self.root), "README.md")
            self.assertIsNone(runlog.repo_relative(self.base / "outside", self.root))
            self.assertEqual(runlog.dominant_items({"files_written": [name]}), ["3500123"])

    def test_forced_private_files_blocked_in_toolkit(self):
        self.command("git", "add", "contributions/README.md")
        self.script("check_evidence")
        for name in (".contrib-data-dir", "contributions/2026-sprint-50.md", "SPRINT-50-TODO.md",
                     "contributions/issues/3500123/PLAN.md", "profile/expertise.md",
                     ".contrib-data/contributions/runs/sample.json", "contributions/history.md"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("sample")
            self.command("git", "check-ignore", name)
            self.command("git", "add", "-f", "--", name)
            self.script("check_evidence", code=1)
            self.command("git", "rm", "-q", "--cached", "--", name)
            self.script("check_evidence")

    def test_generated_sprint_matches_checkout(self):
        generate_sprint.generate(self.base / "generated")
        for name in generate_sprint.SCENARIOS:
            def snapshot(folder):
                return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
            self.assertEqual(snapshot(self.base / "generated" / name), snapshot(sb.EVALS / "fixtures" / name))

    def test_fixture_harvest_and_refresh_never_use_host_configuration(self):
        for case_name, groups in [("smoke", 3), ("log-add-day", 3), ("log-same-day", 2),
                                  ("retro-proposes-not-edits", 1)]:
            with self.subTest(case_name):
                case = sb.load_case(sb.find_cases("*/" + case_name)[0])
                scenario = sb.EVALS / "fixtures" / case["meta"]["scenario"]
                server, port = sb.start_server(scenario, self.base / (case_name + ".jsonl"))
                self.addCleanup(sb.stop_proc, server)
                with patch.dict(os.environ, CONTRIB_DATA_DIR=str(self.other), CONTRIB_USER="wrong"):
                    box = sb.Sandbox(case, "with", case["meta"]["today"], f"http://127.0.0.1:{port}/api/v4").build()
                    self.addCleanup(box.cleanup)
                    env = box.env()
                self.assertEqual(env["CONTRIB_DATA_DIR"], str(box.dir))
                self.assertEqual(env["CONTRIB_USER"], "example")

                def run(script, *args):
                    p = subprocess.run(["scripts/contrib/" + script + ".sh", *args], cwd=box.dir, env=env,
                                       text=True, capture_output=True, timeout=15)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    return p.stdout
                result = json.loads(run("harvest", "--json"))
                self.assertEqual(len(result["unlogged"]), groups)
                self.assertIn("8100002", run("notes", "ai_context#9100002"))
                run("refresh", "contributions/2026-sprint-17.md")
                self.assertTrue((box.dir / "contributions/history.md").is_file())
                self.assertFalse((self.other / ".cache").exists())
                self.assertFalse((self.other / "contributions/history.md").exists())
                self.assertNotIn('"status": 404', (self.base / (case_name + ".jsonl")).read_text())


if __name__ == "__main__":
    unittest.main()
