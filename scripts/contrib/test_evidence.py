"""Offline capture, reviewer and Git boundary tests in disposable checkouts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import check_evidence as policy
import codex_runlog
import evidence
import legacy_evidence as legacy


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Sample", GIT_COMMITTER_NAME="Sample",
                        GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        self.env.pop("GIT_INDEX_FILE", None)
        self.run_cmd("git", "init", "-q")
        for name in ("scripts/contrib/data_dir.py", "scripts/contrib/evidence.py", "scripts/contrib/check_evidence.py"):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(evidence.data_dir.TOOLKIT / name, dest)
        shutil.copyfile(evidence.data_dir.TOOLKIT / "scripts/contrib/data.gitignore", self.root / ".gitignore")
        (self.root / "contributions").mkdir()
        self.env.update(CONTRIB_DATA_DIR=str(self.root), EVAL_DDEV_DIR=str(self.root))
        self.issue = self.root / "contributions/issues/123"
        self.folder = self.issue / "evidence"
        self.local = self.folder / "local"
        self.checker = "scripts/contrib/check_evidence.py"
        self.run_cmd("git", "add", ".")
        self.run_cmd("git", "commit", "-qm", "base")

    def run_cmd(self, *cmd, code=0):
        r = subprocess.run(cmd, cwd=self.root, env=self.env, text=True, capture_output=True)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout + r.stderr

    def test_capture_preserves_failure_privately_and_counts(self):
        cmd = (sys.executable, "scripts/contrib/evidence.py", "capture", "123", "base-1", "--",
               sys.executable, "-c", 'import sys; print("<html>PRIVATE</html>"); '
               'print("ENV=PRIVATE", file=sys.stderr); print("Tests: 4, Assertions: 9, Failures: 1."); sys.exit(7)')
        self.assertNotIn("PRIVATE", self.run_cmd(*cmd, code=7))
        log = self.local / "base-1.log"
        self.assertEqual(log.read_text().count("PRIVATE"), 2)
        self.assertEqual(log.stat().st_mode & 0o077, 0)
        self.assertEqual(self.local.stat().st_mode & 0o077, 0)
        data = (self.folder / "base-1.summary.json").read_bytes()
        self.assertTrue(policy.valid(data))
        self.assertNotIn(b"PRIVATE", data)
        record = json.loads(data)
        self.assertEqual((record["exit_code"], record["tests"], record["failures"]), (7, 4, 1))
        self.run_cmd(*cmd, code=2)
        self.run_cmd("git", "add", ".")
        self.assertEqual(self.run_cmd("git", "diff", "--cached", "--name-only").strip(),
                         "contributions/issues/123/evidence/base-1.summary.json")
        self.run_cmd(sys.executable, self.checker)

    def test_ignored_and_force_added_raw_captures(self):
        self.local.mkdir(parents=True)
        for name in ("evidence/local/page.summary.json", "evidence/nested/result.log", "evidence/env.txt",
                     "evidence/data.json", "page.html", ".env.local", "evidence/local/cookie"):
            dest = self.issue / name
            dest.parent.mkdir(exist_ok=True)
            dest.write_text("PRIVATE")
            self.run_cmd("git", "check-ignore", str(dest))
        self.run_cmd(sys.executable, self.checker, "--install")
        self.run_cmd("git", "add", "-f", str(self.issue))
        self.assertNotIn("PRIVATE", self.run_cmd("git", "hook", "run", "pre-commit", code=1))
        self.run_cmd("git", "commit", "-qm", "must fail", code=1)

    def test_index_not_worktree_and_commit_range(self):
        self.folder.mkdir(parents=True)
        dst = self.folder / "capture.summary.json"
        dst.write_text('{"at":"2026-01-13T00:00:00Z","exit_code":0,"body":"PRIVATE"}')
        self.run_cmd("git", "add", ".")
        dst.write_bytes(policy.encode(dict(at="2026-01-13T00:00:00Z", exit_code=0)))
        self.run_cmd(sys.executable, self.checker, code=1)
        base = self.run_cmd("git", "rev-parse", "HEAD").strip()
        self.run_cmd("git", "commit", "-qm", "bad")
        self.run_cmd("git", "add", ".")
        self.run_cmd("git", "commit", "-qm", "fixed")
        head = self.run_cmd("git", "rev-parse", "HEAD").strip()
        self.run_cmd(sys.executable, self.checker, "--range", base, head, code=1)
        self.run_cmd(sys.executable, self.checker, "--range", self.run_cmd("git", "rev-parse", "HEAD^").strip(), head)

    def test_private_review_and_retro_summary(self):
        with patch.object(evidence, "ROOT", self.root):
            raw = evidence.reviewer_path(self.folder / "review-1.json")
            self.assertEqual(raw.parent, self.local)
            record = dict(role="plan-review", at="2026-01-13T00:00:00Z", base="a"*40, head="b"*40,
                          status="ok", served={"claude-opus-5-5": 1}, findings=[{"claim": "PRIVATE"}],
                          inputs={"PRIVATE": "digest"}, cost_usd_nominal=0.24)
            evidence.save_review(raw, record)
            self.assertIn("PRIVATE", raw.read_text())
            receipt = evidence.summary_path(raw).read_bytes()
            self.assertTrue(policy.valid(receipt))
            self.assertNotIn(b"PRIVATE", receipt)
            self.assertIn("123\tplan-review\tok\tclaude-opus-5-5\t1\t0.24", codex_runlog.reviewers(1, self.root))
            cold = evidence.reviewer_path(self.local / "cold-read.json")
            del record["role"]
            record.update(status="invalid:error PRIVATE", served={"PRIVATE": 1})
            summary = evidence.save_review(cold, record)
            self.assertNotIn("PRIVATE", json.dumps(summary))
            self.assertNotIn("cold-read", codex_runlog.reviewers(1, self.root))

    def test_no_symlink_escape_or_nonlocal_project_output(self):
        self.folder.mkdir(parents=True)
        self.local.symlink_to(self.root)
        with patch.object(evidence, "ROOT", self.root):
            for path in (self.local / "review.json", self.issue / "output.json"):
                with self.assertRaises(ValueError):
                    evidence.reviewer_path(path)

    def test_archive_fields_and_same_size_tampering(self):
        folder = self.local / "legacy"
        folder.mkdir(parents=True)
        (self.issue / "LEDGER.md").write_text("record")
        raw = folder / "suites.txt"
        raw.write_text("PRIVATE\nTests: 8, Assertions: 12, Failures: 1, Deprecations: 2.\nOK (1 test, 3 assertions)\n")
        hashes = {}
        data = legacy.archive(folder, ["LEDGER.md"], hashes)
        self.assertNotIn(b"PRIVATE", data)
        self.assertEqual([8, 1], [r["tests"] for r in json.loads(data)["captures"]["suites-txt"]["phpunit"]])
        self.assertFalse(policy.valid(data))
        self.assertTrue(policy.valid(data, archive=True))
        index = self.folder / "legacy.summary.json"
        index.write_bytes(data)
        (self.local / "legacy-sha256.json").write_bytes(policy.encode(hashes))
        self.assertEqual((1, 1, 0), legacy.verify(self.root))
        self.run_cmd("git", "add", ".")
        self.run_cmd(sys.executable, self.checker)
        raw.write_text(raw.read_text().replace("PRIVATE", "CHANGED"))
        with self.assertRaises(ValueError):
            legacy.verify(self.root)
        bad = json.loads(data)
        bad["captures"]["suites-txt"]["phpunit"][0]["body"] = "PRIVATE"
        index.write_bytes(policy.encode(bad))
        self.run_cmd("git", "add", ".")
        self.run_cmd(sys.executable, self.checker, code=1)

    def test_legacy_labels_cannot_silently_collide(self):
        self.local.mkdir(parents=True)
        for name in ("probe.txt", "probe-txt"):
            (self.local / name).write_text("PRIVATE")
        with self.assertRaises(ValueError):
            legacy.archive(self.local, ["PLAN.md"])
        with self.assertRaises(ValueError):
            evidence.summary_path(self.local / "legacy.log")

    def test_replay_keeps_html_and_session_private(self):
        scripts = self.issue / "scripts"
        scripts.mkdir(parents=True)
        replay = scripts / "request.sh"
        shutil.copyfile(evidence.data_dir.TOOLKIT / "contributions/templates/scripts/http-replay.sh", replay)
        self.env["PATH"] = str(scripts) + os.pathsep + self.env["PATH"]
        for cmd, script in {
            "ddev": "echo PRIVATE",
            "curl": """while [ $# -gt 0 ]; do
  case "$1" in
    -c) echo SESS_PRIVATE > "$2"; exit 0 ;;
    -o) if [ "$2" != /dev/null ]; then echo '<html>PRIVATE</html>' > "$2"; echo 200; exit 0; fi ;;
  esac
  shift
done
exit 1""",
        }.items():
            f = scripts / cmd
            f.write_text("#!/bin/sh\n" + script + "\n")
            f.chmod(0o755)
        self.assertNotIn("PRIVATE", self.run_cmd("bash", replay, "login"))
        self.assertEqual("HTTP 200\n", self.run_cmd("bash", replay, "control"))
        self.assertTrue(any("PRIVATE" in f.read_text() for f in self.local.glob("*/response.body")))
        self.assertTrue(any("PRIVATE" in f.read_text() for f in self.local.glob("*/drupal.log")))
        self.run_cmd("bash", replay, "../escape", code=2)


if __name__ == "__main__":
    unittest.main()
