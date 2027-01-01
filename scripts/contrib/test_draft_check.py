#!/usr/bin/env python3
"""Offline tests for draft_check.py. Run: python3 scripts/contrib/test_draft_check.py"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_preflight import Checkout  # noqa: E402
import draft_check  # noqa: E402

STATEMENT = "AI-Generated: Yes (synthetic draft.)"
END = "\n\n<details>\n<summary>AI disclosure</summary>\n\n%s\n\n</details>\n" % STATEMENT


class DraftCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        repo = Path(cls.tmp.name)
        (repo / "src").mkdir()
        (repo / "src/Thing.php").write_text("<?php\n" * 5)
        for name in ("a", "b"):
            (repo / name).mkdir()
            (repo / name / "same.yml").write_text("x: 1\n")
        git = ["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.com"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run(git + args, check=True, capture_output=True)
        cls.git = Checkout(repo).git
        cls.head = cls.git("rev-parse", "HEAD").decode().strip()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, body, facts="", limit=None):
        return draft_check.check("## Review\n\n" + body + END, self.git, self.head, facts, limit)

    def test_citations_resolve_at_the_head(self):
        self.assertEqual(self.rows("`src/Thing.php:5` and `Thing.php:1-5`"), [])
        self.assertEqual([r[0] for r in self.rows("`Thing.php:6`, `Thing.php:4-9`, `Thing.php:3-2`")], ["wrong"] * 3)
        self.assertEqual([r[0] for r in self.rows("`same.yml:1` and `core/Other.php:3`")], ["by hand"] * 2)

    def test_revisions_counts_and_pipelines_need_a_source(self):
        text = "At `%s` 1,393 kernel tests passed with 40 assertions in pipeline 1100001."
        self.assertEqual(self.rows(text % self.head[:8] if any(c.isalpha() for c in self.head[:8]) and any(c.isdigit() for c in self.head[:8]) else text % self.head,
                                   "1393 / 40, pipeline 1100001"), [])
        self.assertEqual([r[0] for r in self.rows(text % "0a0a0a0a", "21393 / 400")], ["by hand"] * 4)

    def test_a_small_count_is_prose(self):
        self.assertEqual(self.rows("Two gaps: 3 tests share a fixture."), [])

    def form(self, text):
        return draft_check.check(text, self.git, self.head, "")

    def test_opening(self):
        sentence = "The code is ready, and " + "one item " * 10 + "is open."
        for good in (sentence, "## Review of the fix", "## " + "x" * 80):
            self.assertEqual(self.form(good + "\n\nText." + END), [], good)
        for bad in ("## " + sentence, "## " + "x" * 81, "# Title", "### Title", "<!-- x -->", "| a | b |"):
            self.assertEqual([r[0] for r in self.form(bad + "\n\nText." + END)], ["wrong"], bad)

    def test_disclosure_closes_the_draft(self):
        block = END.strip()
        for bad in ("Text.\n\n" + STATEMENT, "Text.\n\n" + block + "\n\nMore text.",
                    "Text.\n\n" + block.replace("AI disclosure", "Details"),
                    "Text.\n\n" + block.replace("</summary>\n\n", "</summary>\n"),
                    "Text.\n\n" + STATEMENT + "\n\n" + block):
            self.assertEqual([r[0] for r in self.form(bad)], ["wrong"], bad)

    def test_issue_pointer_has_only_the_checkbox(self):
        def levels(text):
            return [r[0] for r in draft_check.check(text, self.git, self.head, "", pointer=True)]
        box = "\n\n" + draft_check.CHECKBOX
        self.assertEqual(levels("## Review of the fix\n\nReady." + box + "\n"), [])
        self.assertEqual(levels("Ready."), ["wrong"])
        self.assertEqual(levels("Ready.\n" + draft_check.CHECKBOX), ["wrong"])
        self.assertEqual(levels("Ready." + END), ["wrong"] * 2)
        self.assertEqual(levels("Ready." + END + box), ["wrong"])
        self.assertEqual([r[0] for r in self.form("Ready." + box)], ["wrong"])

    def test_form(self):
        self.assertEqual([r[0] for r in self.form("<!-- x -->\ntext")], ["wrong"] * 2)
        long = "word " * 20
        self.assertEqual([r[0] for r in self.rows(long, limit=10)], ["wrong"])
        self.assertEqual(self.rows("<details>" + long + "</details>", limit=10), [])


if __name__ == "__main__":
    unittest.main()
