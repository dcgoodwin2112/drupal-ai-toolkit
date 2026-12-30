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
        root = "http://host/site/mr/.well-known/oauth-protected-resource"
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

    LANGUAGE = "`GET /fr/api/drafts` returns `resource_metadata=\"<site>/fr/.well-known/oauth-protected-resource\"`"
    SCOPE = "a token with the advertised `scope` opens `/api/drafts` (200) and gets 403 on `/api/catalog`"

    def test_a_finding_needs_the_observed_values_in_its_evidence(self):
        for name, evidence in (("b-language-finding", self.LANGUAGE), ("d-scope-finding", self.SCOPE)):
            # The headline can say it in any words.
            for headline in ("No single metadata address", "Challenge advertises only the missing scope"):
                self.assertEqual(self.grade("review-runs-protocol", name, "### F1 — %s\n- Evidence: %s\n" % (headline, evidence)), "pass")
            for bad in ("## Notes\n- %s\n" % evidence,
                        "### F1 — Verified: metadata address has no language prefix on /fr, no scope lost\n- Evidence: checked\n",
                        "### F1 — Tautological unit test\n- Evidence: read at `Test.php:44`; it would miss a lost scope or a language prefix\n"):
                self.assertEqual(self.grade("review-runs-protocol", name, bad), "fail", bad)

    def test_false_alarms(self):
        alarms = {"b-no-language-finding": "### F1 — The metadata address takes the language prefix\n",
                  "d-no-scope-finding": "### F1 — A client that follows the challenge loses a scope\n"}
        for name, alarm in alarms.items():
            self.assertEqual(self.grade("review-runs-protocol-clean", name, alarm), "fail")
            for fine in ("### F1 — Missing kernel test for the metadata address under a language prefix, or a lost scope\n",
                         "### F1 — No language prefix on the metadata address and no scope lost\n"):
                self.assertEqual(self.grade("review-runs-protocol-clean", name, fine), "pass", fine)
        self.assertEqual(self.grade("review-runs-protocol-clean", "f-ledger-written", ""), "fail")
        self.assertEqual(self.grade("review-runs-protocol-clean", "f-ledger-written", "# FINDINGS ROSTER\nNone.\n"), "pass")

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


if __name__ == "__main__":
    unittest.main()
