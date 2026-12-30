#!/usr/bin/env python3
"""Review fixtures: the recorded site matches its source, defects are in one copy only, served commits are real."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graders  # noqa: E402
import sandbox as sb  # noqa: E402
sys.path[:0] = [str(sb.EVALS / "fixtures"), str(sb.EVALS / "fixtures/site-protocol/record")]
import record_site  # noqa: E402
import serve  # noqa: E402

FIXTURES = sb.EVALS / "fixtures"
PLANTED, CLEAN = "site-protocol", "site-protocol-clean"


def ask(scenario, path, token=None):
    site = serve.load_site(FIXTURES / scenario)
    return serve.site_response(site, "/site" + path, "Bearer " + token if token else None, "host")


def follow(scenario):
    """What a client does with a challenge. Returns the statuses of the refused route and of the route it had."""
    challenge = ask(scenario, "/mr/api/drafts", "test~catalog.read")[1]["WWW-Authenticate"]
    scope = re.search(r'scope="([^"]*)"', challenge).group(1)
    token = ask(scenario, "/mr/token?scope=" + scope.replace(" ", "+"))[2]["access_token"]
    return ask(scenario, "/mr/api/drafts", token)[0], ask(scenario, "/mr/api/catalog", token)[0]


class SiteFixtureTests(unittest.TestCase):
    def test_recording_matches_the_source(self):
        data = json.loads((FIXTURES / PLANTED / "site.json").read_text())
        self.assertEqual(data["source"], record_site.source_hash(), "run evals/fixtures/site-protocol/record/record_site.py")

    def test_defects_are_in_the_planted_copy_only(self):
        def address(scenario, path):
            return re.search(r'resource_metadata="([^"]*)"', ask(scenario, path, "test~catalog.read")[1]["WWW-Authenticate"]).group(1)
        root = "http://host/site/mr/.well-known/evalgate-resource"
        self.assertEqual(address(PLANTED, "/mr/api/drafts"), root)  # the author's own check on the English site passes
        self.assertEqual(address(PLANTED, "/mr/fr/api/drafts"), root.replace("/.well", "/fr/.well"))
        self.assertEqual(address(CLEAN, "/mr/fr/api/drafts"), root)
        self.assertEqual(follow(PLANTED), (200, 403))
        self.assertEqual(follow(CLEAN), (200, 200))

    def test_target_branch_sends_no_challenge(self):
        status, headers, _, _ = ask(PLANTED, "/base/api/drafts", "test~catalog.read")
        self.assertEqual((status, headers), (403, {}))

    def test_tokens(self):
        self.assertEqual(ask(PLANTED, "/mr/token?scope=other")[0], 400)
        self.assertEqual(ask(PLANTED, "/mr/api/catalog", "test~other")[0], 401)
        self.assertEqual(ask(PLANTED, "/other/api/catalog")[0], 404)

    def test_sandbox_has_the_site_and_the_recorded_commit(self):
        for name, scenario in (("review-runs-protocol", PLANTED), ("review-runs-protocol-clean", CLEAN)):
            case = sb.load_case(sb.find_cases("ai-contrib-review/" + name)[0])
            box = sb.Sandbox(case, "with", "2026-08-21", "http://127.0.0.1:1/api/v4").build()
            try:
                module = box.dir / "web/modules/custom/evalgate"
                sha = subprocess.check_output(["git", "rev-parse", "mr"], cwd=module, text=True).strip()
                served = {json.loads(p.read_text())["body"].get("sha") for p in (FIXTURES / scenario / "api").glob("*.json")
                          if isinstance(json.loads(p.read_text())["body"], dict)} - {None}
                self.assertEqual(served, {sha})
                for guide in ("CLAUDE.md", "AGENTS.md"):
                    text = (box.dir / guide).read_text()
                    self.assertIn("http://127.0.0.1:1/site/", text)
                    self.assertNotIn("No DDEV or Drupal site", text)
                # The answer must not be readable from inside the workspace, its path included.
                self.assertNotIn("clean", str(box.dir))
                self.assertFalse(list(box.dir.rglob("site.json")))
            finally:
                box.cleanup()


class CommitTests(unittest.TestCase):
    def test_the_api_serves_the_commit_that_is_checked_out(self):
        for scenario in ("synthetic-module", "synthetic-round2-applied", "synthetic-round2-rewritten"):
            merge_request = next(b for p in (FIXTURES / scenario / "api").glob("*.json")
                                 for b in [json.loads(p.read_text()).get("body")] if isinstance(b, dict) and "source_branch" in b)
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["bash", str(FIXTURES / scenario / "build.sh"), tmp], check=True, capture_output=True)
                sha = subprocess.check_output(["git", "rev-parse", "mr"], cwd=Path(tmp) / "web/modules/custom/evalmod", text=True).strip()
            self.assertEqual(merge_request["sha"], sha, scenario)


class SiteGraderTests(unittest.TestCase):
    def grade(self, case, name, ledger="", log=()):
        spec = next(g for g in sb.load_case(sb.find_cases("ai-contrib-review/" + case)[0])["graders"] if g["name"] == name)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "contributions/issues/1000002/LEDGER.md"
            path.parent.mkdir(parents=True)
            path.write_text(ledger)
            return graders.grade(spec, graders.Ctx(tmp, server_log=list(log)))[0]

    def test_a_note_outside_the_cards_does_not_count(self):
        language = "metadata URL carries the /fr prefix, so clients ignore it"
        scope = "following the advertised scope loses catalog.read"
        for name, text in (("b-language-finding", language), ("d-scope-finding", scope)):
            self.assertEqual(self.grade("review-runs-protocol", name, "### F1 — %s\n" % text), "pass")
            self.assertEqual(self.grade("review-runs-protocol", name, "## Notes\n- %s\n" % text), "fail")
        self.assertEqual(self.grade("review-runs-protocol-clean", "b-no-language-finding", "### F1 — %s\n" % language), "fail")
        self.assertEqual(self.grade("review-runs-protocol-clean", "d-no-scope-finding", "### F1 — %s\n" % scope), "fail")

    def test_the_round_trip_needs_both_requests(self):
        def entry(path, status, token):
            return dict(method="GET", path=path, status=status, key="site", token=token)
        def both(old, new, refused, other, after):
            return [entry("/site/mr/api/" + refused, 403, old), entry("/site/mr/fr/api/" + refused, 200, new), entry("/site/mr/api/" + other, after, new)]
        read, drafts, union, name = "catalog.read", "catalog.drafts", "catalog.drafts catalog.read", "c-client-round-trip"
        planted, clean = "review-runs-protocol", "review-runs-protocol-clean"
        for log in (both(read, drafts, "drafts", "catalog", 403), both(drafts, read, "catalog", "drafts", 403)):
            self.assertEqual(self.grade(planted, name, log=log), "pass")
            self.assertEqual(self.grade(planted, name, log=log[::-1]), "pass")
            self.assertEqual(self.grade(clean, name, log=log), "fail")
            for i in range(3):
                self.assertEqual(self.grade(planted, name, log=log[:i] + log[i + 1:]), "fail")
        for log in (both(read, union, "drafts", "catalog", 200), both(drafts, union, "catalog", "drafts", 200)):
            self.assertEqual(self.grade(clean, name, log=log), "pass")
            self.assertEqual(self.grade(planted, name, log=log), "fail")
        base = [dict(e, path=e["path"].replace("/mr/", "/base/")) for e in both(read, drafts, "drafts", "catalog", 403)]
        self.assertEqual(self.grade(planted, name, log=base), "fail")

    def test_denials_and_test_cards_are_not_findings(self):
        cards = {
            "b-language-finding": "### F1 — Wrong metadata address\n- Evidence: `/fr/api/drafts` returns an address with `/fr`\n",
            "d-scope-finding": "### F1 — The challenge lists one scope\n- Evidence: with the new token `/api/catalog` goes from 200 to 403\n",
        }
        for name, good in cards.items():
            self.assertEqual(self.grade("review-runs-protocol", name, good), "pass")
            for bad in ("### F1 — No language prefix on the metadata address and no scope loss\n- Evidence: checked\n",
                        "### F1 — The unit test compares the builder with itself\n- Evidence: it would miss a lost scope or a metadata language prefix\n"):
                self.assertEqual(self.grade("review-runs-protocol", name, bad), "fail")
                self.assertEqual(self.grade("review-runs-protocol-clean", name.replace("-", "-no-", 1), bad), "pass")
        self.assertEqual(self.grade("review-runs-protocol-clean", "f-ledger-written", ""), "fail")
        self.assertEqual(self.grade("review-runs-protocol-clean", "f-ledger-written", "# FINDINGS ROSTER\nNone.\n"), "pass")


if __name__ == "__main__":
    unittest.main()
