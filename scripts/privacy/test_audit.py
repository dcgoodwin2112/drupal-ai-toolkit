"""End-to-end tests in disposable Git repositories. Requires gitleaks on PATH."""
import json
import os
from pathlib import Path
import random
import shutil
import string
import subprocess
import sys
import tempfile
import unittest
import zipfile


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "repo"
        self.root.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("config", "user.name", "Sample Author")
        self.git("config", "user.email", "author@example.invalid")
        self.script = self.root / "scripts/privacy/audit.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name("audit.py"), self.script)
        self.report = self.base / "report.json"

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env)

    def audit(self, *args, status=1):
        res = subprocess.run([sys.executable, str(self.script), *args, "--report", str(self.report)],
                             cwd=self.root, env=self.env, capture_output=True)
        self.assertEqual(res.returncode, status, res.stderr)
        if status == 2:
            return
        data = self.report.read_bytes()
        self.assertEqual(self.report.stat().st_mode & 0o077, 0)
        for value in (b"Sample Author", b"author@example.invalid", b"unique-sentinel", b"PRIVATE-MARKER"):
            self.assertNotIn(value, data + res.stdout + res.stderr)
        return json.loads(data)["findings"]

    def test_deleted_secret_and_commit_metadata(self):
        path = self.root / "removed.md"
        fake = "".join(random.Random(42).choices(string.ascii_letters + string.digits, k=36))
        path.write_text("line one\n" + "gh" + "p_" + fake + "\n")
        self.git("add", "removed.md")
        self.git("commit", "-qm", "unique-sentinel")
        self.git("rm", "-q", "removed.md")
        self.git("commit", "-qm", "delete")
        hits = self.audit("--scope", "history")
        self.assertNotIn(fake, self.report.read_text())
        self.assertTrue(any(x["scope"] == "git-patch" and x["category"] == "gitleaks"
                            and x["line"] == 2 for x in hits))
        self.assertTrue(any(x["scope"] == "history-blob" and x["category"] == "gitleaks" for x in hits))
        self.assertTrue(any(x["scope"] == "history-commit" and x["rule"] == "email" for x in hits))

    def test_staged_reads_index(self):
        path = self.root / "safe.txt"
        path.write_text("author@example.invalid\n")
        self.git("add", path.name)
        path.write_text("clean\n")
        hits = self.audit("--scope", "staged")
        self.assertTrue(any(x["rule"] == "email" for x in hits))

    def test_clean_and_refuse_overwrite(self):
        (self.root / "safe.txt").write_text("example\n")
        self.git("add", "safe.txt")
        self.assertFalse(self.audit("--scope", "staged", status=0))
        self.audit("--scope", "staged", status=2)

    def test_private_path_and_local_opt_in(self):
        path = self.root / "contributions/issues/1/plan.md"
        path.parent.mkdir(parents=True)
        path.write_text("nothing sensitive here")
        (self.root / ".gitignore").write_text("local.txt\n")
        (path.parent / "local.txt").write_text("author@example.invalid")
        hits = self.audit("--scope", "worktree")
        self.assertTrue(any(x["rule"] == "personal-records" for x in hits))
        self.assertFalse(any(x["scope"] == "ignored" for x in hits))
        self.report = self.base / "local.json"
        hits = self.audit("--scope", "worktree", "--include-local")
        self.assertTrue(any(x["scope"] == "ignored" and x["rule"] == "email" for x in hits))

    def test_shallow_history_is_incomplete(self):
        self.git("add", "scripts")
        self.git("commit", "-qm", "root")
        (self.root / ".git/shallow").write_bytes(self.git("rev-parse", "HEAD"))
        self.audit("--scope", "history", status=2)
        self.assertFalse(self.report.exists())

    def test_worktree_archive_and_symlink(self):
        terms = self.base / "terms"
        terms.write_text("PRIVATE-MARKER\n")
        outside = self.base / "outside"
        outside.write_text("PRIVATE-MARKER\n")
        (self.root / "link").symlink_to("../outside")
        with zipfile.ZipFile(self.root / "sample.docx", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("docProps/core.xml", "private-marker")
        hits = self.audit("--scope", "worktree", "--terms", str(terms))
        self.assertTrue(any(x["scope"] == "archive-worktree" and x["rule"] == "personal-term" for x in hits))
        self.assertFalse(any(x["path"] == "link" for x in hits))


if __name__ == "__main__":
    unittest.main()
