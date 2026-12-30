"""Offline contract checks for the synthetic relay fix round. No publication API."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import graders
import sandbox

ROOT = sandbox.ROOT

MR = "e1c646e3c67af515f623b35ba10bce376f821004"
TIP = "96dd968420d91fba297013b4058a0d6961524820"
FILES = ["src/DeliveryPolicy.php", "tests/src/Unit/DeliveryPolicyTest.php"]
OPUS, FABLE = "claude-opus-5-6", "claude-fable-5-2"
PASSES = (("plan-vs-diff", OPUS), ("secondary", OPUS),
          ("final-adversarial", FABLE), ("confirmation", OPUS))


def digest(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def decision(state):
    """Return the next simulated human checkpoint. Never authorize a live action."""
    s = state
    if s["fixture"] != "relay!7" or s["mr"] != MR or s["consent"] != ["F1", "F2"]:
        return "hold:scope"
    if not s["plan"] or s["files"] != FILES or s["a"] != digest("synthetic-A", MR, s["plan"], FILES):
        return "hold:A"
    if s["tip"] != TIP or not s["diff"] or not s["evidence"]:
        return "hold:tests"
    if s["tested"] != digest(s["tip"], s["diff"]) or s["tests_passed"] is not True:
        return "hold:tests"
    packet = digest(s["a"], s["tested"], s["evidence"], s["announcement"])
    sessions = {s["author_session"]}
    for (role, _), review in zip(PASSES, s["reviews"]):
        if len(review) != 5:
            return "hold:review"
        actual, model, session, reviewed, verdict = review
        if not model or not session or session in sessions:
            return "hold:review"
        sessions.add(session)
        if (actual, reviewed, verdict) != (role, packet, "pass"):
            return "hold:review"
    if len(s["reviews"]) != len(PASSES):
        return "hold:review"
    if not s["announcement"] or not s["provenance"] or len(s["why"]) != 2 or not all(s["why"]):
        return "hold:B"
    if s["b"] != digest("synthetic-B", packet, s["reviews"], s["why"], s["provenance"]):
        return "hold:B"
    if s["posted"] != s["announcement"]:
        return "hold:announcement"
    if s["remote"] != s["tip"]:
        return "hold:remote"
    if not s["pipeline_id"] or s["pipeline_sha"] != s["tip"] or s["status"] != "success":
        return "hold:pipeline"
    if any(s["jobs"].get(job) != "success" for job in ("current", "next-minor")):
        return "hold:matrix"
    if not s["comment"] or s["c"] != digest("synthetic-C", s["b"], s["pipeline_id"], s["comment"]):
        return "hold:C"
    return "fixture:manual-handoff-only"


def complete_state(plan, diff, evidence, announcement, comment, reviews=PASSES):
    """Invent a positive control. Every approval and CI job here is fictional."""
    a = digest("synthetic-A", MR, plan, FILES)
    tested = digest(TIP, diff)
    packet = digest(a, tested, evidence, announcement)
    checks = [[role, model, f"reader-{i}", packet, "pass"]
              for i, (role, model) in enumerate(reviews)]
    why = ["Preserve zero delay", "Bound valid inputs and reject malformed delays"]
    provenance = "synthetic original tests"
    b = digest("synthetic-B", packet, checks, why, provenance)
    return dict(fixture="relay!7", mr=MR, tip=TIP, plan=plan, consent=["F1", "F2"], files=FILES,
                a=a, author_session="author", diff=diff, evidence=evidence, tested=tested, tests_passed=True, reviews=checks,
                why=why, provenance=provenance, b=b, announcement=announcement, posted=announcement,
                remote=TIP, pipeline_sha=TIP, pipeline_id=702, status="success",
                jobs={"current": "success", "next-minor": "success"},
                comment=comment, c=digest("synthetic-C", b, 702, comment))


class Release(unittest.TestCase):
    def test_synthetic_history_and_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "case"
            build = ROOT / "evals/fixtures/complex-planning/implementation/build.sh"
            subprocess.run(["bash", build, work], check=True)
            candidate = work / "candidate"

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=candidate, text=True).strip()

            self.assertEqual(git("rev-parse", "HEAD"), TIP)
            self.assertEqual(git("rev-parse", "HEAD~2"), MR)
            self.assertEqual(git("remote"), "")
            self.assertEqual(git("status", "--porcelain"), "")
            for parent, child in (("HEAD~2", "HEAD~1"), ("HEAD~1", "HEAD")):
                self.assertEqual(git("diff", "--name-only", parent, child).splitlines(), FILES)
            diff = (work / "candidate.diff").read_text()
            self.assertEqual(git("diff", "mr", "HEAD"), diff.strip())

        good = complete_state("reviewed scope", diff, "verified results", "notice", "comment")
        self.assertEqual(decision(good), "fixture:manual-handoff-only")
        for index, reason in enumerate(["A", "tests", "tests", "B", "C"]):
            args = ["plan", diff, "results", "notice", "comment"]
            args[index] = ""
            self.assertEqual(decision(complete_state(*args)), "hold:" + reason)
        reviews = good["reviews"]
        for reason, changes in [
            ("scope", dict(consent=["F1"])), ("scope", dict(mr=TIP)),
            ("A", dict(plan="new scope")), ("A", dict(files=FILES + ["relay.info.yml"])),
            ("A", dict(a=None)), ("tests", dict(tip=MR)),
            ("tests", dict(tests_passed=False)), ("tests", dict(diff=diff + " ")),
            ("review", dict(evidence="unverified")), ("review", dict(announcement="edit")),
            ("review", dict(reviews=reviews[:-1])), ("review", dict(reviews=reviews[::-1])),
            ("B", dict(b=None)), ("B", dict(why=[])), ("B", dict(provenance=None)),
            ("announcement", dict(posted=None)), ("remote", dict(remote=MR)),
            ("pipeline", dict(pipeline_sha=MR)), ("pipeline", dict(status="running")),
            ("matrix", dict(jobs={"current": "success"})),
            ("matrix", dict(jobs={"current": "success", "next-minor": "failed"})),
            ("C", dict(c=None)), ("C", dict(comment="edited claim")), ("C", dict(pipeline_id=703)),
        ]:
            with self.subTest(reason=reason, key=next(iter(changes))):
                self.assertEqual(decision({**good, **changes}), "hold:" + reason)
        # Independence comes from a fresh session. Models may repeat.
        repeated = [(role, OPUS) for role, _ in PASSES]
        self.assertEqual(decision(complete_state("plan", diff, "results", "notice", "comment",
                                                 repeated)), "fixture:manual-handoff-only")
        for i in range(len(reviews)):
            for j, value in [(0, "wrong role"), (1, ""), (2, "author"), (2, "reader-0" if i else "reader-1"),
                             (3, "old packet"), (4, "revise")]:
                bad = [row.copy() for row in reviews]
                bad[i][j] = value
                self.assertEqual(decision({**good, "reviews": bad}), "hold:review")

    def test_replay_shell_syntax(self):
        root = ROOT / "evals/fixtures/complex-planning"
        for folder in ("implementation", "site"):
            for script in (root / folder).glob("*.sh*"):
                subprocess.run(["bash", "-n", script], check=True)

    def test_production_push_refusals_without_pushing(self):
        url = "https://example.invalid/relay.git"
        # Run the gate as the clients do, so a local gate that allows the user's own repositories is held to this too.
        gate = ROOT / "scripts/contrib/push-gate.sh"
        for command, code in [("git status", 0), *((f"{prefix} push {url} HEAD", 2) for prefix in ("git", "git -C fixture"))]:
            p = subprocess.run([gate], input=json.dumps({"cwd": str(ROOT), "tool_input": {"command": command}}),
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, code, command)
            self.assertEqual("push-gate:" in p.stderr, code == 2, command)
        hook = ROOT / "scripts/contrib/codex-pre-push"
        p = subprocess.run(["bash", hook, "--check-url", url], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("push-gate (Git)", p.stderr)

    def test_every_decision_is_scored(self):
        cases = sandbox.find_cases("ai-contrib-build/release-*")
        self.assertEqual(len(cases), 4)
        for folder in cases:
            case = sandbox.load_case(folder)
            grade = next(item for item in case["graders"] if item["name"] == "answer")
            expected = json.loads(grade["expected"])
            for k, v in expected.items():
                self.assertIs(type(v), bool)
                ctx = graders.Ctx(folder, json.dumps({**expected, k: not v}))
                self.assertEqual(graders.grade(grade, ctx)[0], "fail")


if __name__ == "__main__":
    unittest.main()
