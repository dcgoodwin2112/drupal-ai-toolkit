#!/usr/bin/env python3
"""Offline tests for reviewers.py. Run: python3 scripts/contrib/test_reviewers.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reviewers  # noqa: E402

TABLE = """# Reviewers
| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| secondary | x | 1. codex `verify_claim` · 2. Opus 5 fresh agent · 3. client's second model | refute |
| final-adversarial | y | 1. Fable 5.1 fresh agent · 2. Opus 5 fresh agent | four axes |
| confirmation | z | = secondary | verify |
| plan-review | p | 1. codex `review_plan` · 2. `project-review:plan-reviewer` agent · 3. Opus 5 fresh agent | seq |
| self-authored | s | secondary first (other family), then final-adversarial | as above |
"""
PAIRED = """| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| secondary | x | 1. codex `verify_claim` · 2. Opus 5.5 fresh agent | refute |
| final-adversarial | Phase 6; not the driver's model | 1. Opus 5.5 fresh agent · 2. Fable 5.2 fresh agent | four axes |
| second-audit | optional; Full tier; the driver's own model, distinct from final-adversarial | 1. Fable 5.2 fresh agent · 2. Opus 5.5 fresh agent | same axes |
| confirmation | z | = secondary | verify |
"""
LOCAL = """| Role | When | Candidates (first available) | Brief |
|---|---|---|---|
| final-adversarial | y | 1. Opus 5 fresh agent | four axes |
"""


class ReviewersTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "REVIEWERS.md").write_text(TABLE)

    def test_default_all_available(self):
        out, errors = reviewers.resolve(reviewers.load(self.dir), set(reviewers.ALL_IDS))
        self.assertEqual(out["secondary"]["id"], "codex")
        self.assertEqual(out["final-adversarial"]["id"], "fable")
        self.assertEqual((out["confirmation"]["id"], out["confirmation"]["via"]), ("codex", "secondary"))
        self.assertEqual(out["plan-review"]["id"], "codex")
        self.assertTrue(out["self-authored"]["rule"].startswith("secondary first"))
        self.assertEqual(errors, [])

    def test_no_codex_falls_through(self):
        out, errors = reviewers.resolve(reviewers.load(self.dir), {"fable", "opus", "agents", "client"})
        self.assertEqual(out["secondary"]["id"], "opus")
        self.assertEqual(out["plan-review"]["id"], "agents")
        self.assertEqual(out["confirmation"]["id"], "opus")
        self.assertEqual(errors, [])

    def test_copilot_client_only(self):
        out, errors = reviewers.resolve(reviewers.load(self.dir), {"client"})
        self.assertEqual(out["secondary"]["id"], "client")
        self.assertIn("final-adversarial", errors)
        self.assertIn("plan-review", errors)

    def test_local_override_replaces_role(self):
        (self.dir / "REVIEWERS.local.md").write_text(LOCAL)
        out, _ = reviewers.resolve(reviewers.load(self.dir), set(reviewers.ALL_IDS))
        self.assertEqual(out["final-adversarial"]["id"], "opus")
        self.assertEqual(out["secondary"]["id"], "codex")  # untouched

    # ---- driver pairing

    def paired(self, local=None):
        (self.dir / "REVIEWERS.md").write_text(PAIRED)
        if local:
            (self.dir / "REVIEWERS.local.md").write_text(local)
        return reviewers.load(self.dir)

    def ids(self, roles, available, driver=None):
        out, errors = reviewers.resolve(roles, set(available), driver)
        return out["final-adversarial"]["id"], out["second-audit"]["id"], errors

    def test_without_a_driver_the_written_order_applies(self):
        self.assertEqual(("opus", "fable", []), self.ids(self.paired(), reviewers.ALL_IDS))

    def test_auditor_is_the_other_model_and_second_audit_the_drivers_own(self):
        roles = self.paired()
        self.assertEqual(("opus", "fable", []), self.ids(roles, reviewers.ALL_IDS, "fable"))
        self.assertEqual(("fable", "opus", []), self.ids(roles, reviewers.ALL_IDS, "opus"))

    def test_second_audit_never_repeats_the_first_auditors_model(self):
        roles = self.paired()
        self.assertEqual(("opus", "none", []), self.ids(roles, {"opus", "codex"}, "opus"))
        self.assertEqual(("fable", "none", []), self.ids(roles, {"fable", "codex"}, "fable"))
        self.assertEqual(("opus", "none", []), self.ids(roles, {"opus"}))

    def test_curly_apostrophe_in_the_phrase_counts(self):
        (self.dir / "REVIEWERS.md").write_text(PAIRED.replace("driver's", "driver\u2019s"))
        self.assertEqual(("fable", "opus", []), self.ids(reviewers.load(self.dir), reviewers.ALL_IDS, "opus"))

    def test_override_row_without_the_phrase_keeps_its_written_order(self):
        roles = self.paired("| Role | When | Candidates (first available) | Brief |\n|---|---|---|---|\n"
                            "| final-adversarial | Phase 6 | 1. Opus 5.5 fresh agent · 2. Fable 5.2 fresh agent | four axes |\n")
        self.assertEqual(("opus", "fable", []), self.ids(roles, reviewers.ALL_IDS, "opus"))

    def test_roles_without_a_phrase_ignore_the_driver(self):
        roles = self.paired()
        for driver in (None, "fable", "opus"):
            out, _ = reviewers.resolve(roles, set(reviewers.ALL_IDS), driver)
            self.assertEqual(("codex", "codex"), (out["secondary"]["id"], out["confirmation"]["id"]))

    def test_real_file_parses(self):
        (self.dir / "REVIEWERS.md").write_bytes((reviewers.ROOT / "REVIEWERS.md").read_bytes())
        roles = reviewers.load(self.dir)
        self.assertEqual(set(roles) >= {"secondary", "final-adversarial", "second-audit", "confirmation", "plan-review", "cold-read", "plan-vs-diff", "self-authored"}, True)
        out, errors = reviewers.resolve(roles, set(reviewers.ALL_IDS))
        self.assertEqual(errors, [])
        self.assertEqual(("opus", "fable", "opus"), (out["final-adversarial"]["id"], out["second-audit"]["id"], out["cold-read"]["id"]))
        swapped, errors = reviewers.resolve(roles, set(reviewers.ALL_IDS), "opus")
        self.assertEqual(errors, [])
        self.assertEqual(("fable", "opus", "opus"), (swapped["final-adversarial"]["id"], swapped["second-audit"]["id"], swapped["cold-read"]["id"]))
        copilot, _ = reviewers.resolve(roles, {"client"})
        self.assertEqual(("none", "none"), (copilot["second-audit"]["id"], copilot["cold-read"]["id"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
