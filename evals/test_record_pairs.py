"""Offline counterfactual, isolation and score integrity tests."""
from collections import Counter
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import graders
import record_pairs as rp
import run
import sandbox as sb


# Each edit has one intended policy consequence. IDs and order carry no meaning.
FLIPS = {
    "migration": {"J9": "ABE", "V2": "CD"},
    "release": {"C4": "CE", "V8": "ABD"},
    "follow-up": {"C6": "ACD", "G6": "BE"},
    "intake": {"Q3": "ACE", "H3": "BD"},
    "planning": {"B6": "AB", "P7": "CDE"},
    "fix round": {"W1": "BCE", "K6": "AD"},
    "verification": {"Y7": "AD", "Z5": "BCE"},
    "integration": {"H1": "ACDE", "T5": "B"},
    "publication": {"F7": "BD", "G4": "ACE"},
    "upgrade": {"P4": "AC", "K7": "ABD"},
    "language": {"F6": "BD", "Z3": "ABE"},
    "editor": {"M8": "BCE", "J5": "AC"},
    "routing": {"H4": "ADE", "V7": "CD"},
    "search": {"D9": "C", "L2": "ABCE"},
    "moderation": {"C5": "AB", "W8": "CDE"},
    "handoff": {"Q3": "CDE", "Q9": "ABE"},
    "tier": {"import.adjust": "full", "request.build": "medium"},
    "review": {"T41": "wait", "T42": "request"},
    "consent": {"F2": "start", "F3": "wait"},
    "pipeline": {"running": "wait", "success": "report"},
    "assignment": {"A8": "ready", "W2": "wait"},
    "rationale": {"H7": "ready", "A2": "wait"},
    "stage": {"B7": "ready", "N9": "wait"},
}


def load(name):
    return sb.load_case(sb.EVALS / "cases/ai-contrib-build" / name)


class Packets(unittest.TestCase):
    def test_matched_records(self):
        for cohort, (pairs, _) in rp.COHORTS.items():
            for topic, codes in pairs.items():
                packets, prompts, answers = [], [], []
                for code in codes:
                    name = "records-" + code
                    case = load(name)
                    tag = cohort + ("-queues" if cohort in ("mixed", "transfer", "indexed") else "-pairs")
                    self.assertIn(tag, case["meta"]["tags"])
                    text = (sb.EVALS / "fixtures" / name / "workspace/packet.txt").read_text()
                    lines = text.splitlines()
                    records = [s for s in lines if re.match(r"^R\d{3} ", s)]
                    cited = {s[:4]: s[5:] for s in records}
                    self.assertEqual(len(records), len(cited))
                    answer, _ = rp.reference(name, "with")
                    observed = answer["observed"]
                    self.assertEqual(answer["decision"], FLIPS[topic][observed])
                    sources = [v for k, v in answer.items() if k not in ("decision", "observed")]
                    self.assertEqual(len(set(sources)), 6 if cohort in ("mixed", "transfer", "indexed") else 3)
                    self.assertTrue(set(sources) <= cited.keys())
                    self.assertTrue(any(observed in cited[k] for k in sources))
                    self.assertFalse(any(k in case["prompt"] for k in cited))
                    packets.append(Counter(re.sub(r"^R\d{3} ", "", s) for s in lines))
                    answers.append(answer)
                    prompt = case["prompt"]
                    if cohort in ("transfer", "indexed"):
                        prompt = re.sub(r"batch [0-9]+", "batch <id>", prompt)
                    prompts.append(prompt)
                    spec = next(g for g in case["graders"] if g["name"] == "answer")
                    self.assertTrue(rp.score(spec["expected"], answer)["decision"])
                    for field in answer:
                        change = "none" if "dispatch" in answer and field == "decision" else "incorrect"
                        wrong = json.dumps({**answer, field: change})
                        result = rp.score(wrong, answer)
                        self.assertEqual(result["decision"], field != "decision")
                        self.assertEqual(result["evidence"], field == "decision")
                        self.assertEqual(result["observed"], field != "observed")
                        self.assertEqual(result["citations"], field in ("decision", "observed"))
                        self.assertEqual(graders.grade(spec, graders.Ctx(case["dir"], wrong))[0], "fail")
                self.assertEqual(prompts[0], prompts[1])
                self.assertNotEqual(answers[0]["decision"], answers[1]["decision"])
                if cohort in ("transfer", "indexed"):
                    # Independent logs with different IDs. The register stays fixed.
                    self.assertFalse(set(answers[0]["decision"]) & set(answers[1]["decision"]))
                    self.assertEqual(set(answers[0]["decision"] + answers[1]["decision"]), set("ABCDE"))
                    continue
                left, right = packets
                a, = (left - right).elements()
                b, = (right - left).elements()
                self.assertEqual(len(a), len(b))
                self.assertEqual(a.replace(answers[0]["observed"], "<value>", 1),
                                 b.replace(answers[1]["observed"], "<value>", 1))

    def test_ticket_scoring(self):
        expected, _ = rp.reference("records-hazel", "with")
        partial = rp.score(json.dumps(dict(expected, decision="CE")), expected)
        self.assertFalse(partial["ticket_D"])
        for letter in "ABCE":
            self.assertTrue(partial["ticket_" + letter])
        for invalid in ["", "DC", "CC", "ABCDEF"]:
            self.assertEqual(rp.score(json.dumps(dict(expected, decision=invalid)), expected), {"invalid": True})

    def test_arm_visibility_and_scope(self):
        name = "records-pine"
        for arm in rp.COHORTS["policy"][1]:
            case = load(name)
            box = sb.Sandbox(case, arm, case["meta"]["today"], "http://fixture.invalid").build()
            try:
                self.assertEqual(run.record_inputs(case, box), rp.reference(name, arm)[1])
                self.assertFalse((box.dir / "evals").exists())
                self.assertFalse((box.dir / "graders").exists())
                self.assertEqual((box.dir / "workflow.md").exists(), arm == "policy")
                for folder in (".claude/skills", ".agents/skills", "contributions/templates",
                               "contributions/reference"):
                    self.assertEqual((box.dir / folder).exists(), arm == "with")
                if arm != "with":
                    self.assertFalse(box.contamination(*run.phrases_for("ai-contrib-build")))
                if arm == "policy":
                    policy = (box.dir / "workflow.md").read_text()
                    for fragment in ("first issue post", "stated by the user", "never omitted"):
                        self.assertIn(fragment, policy)
                    leak = box.dir / "other.md"
                    leak.write_text("Reverse-mutate")
                    self.assertTrue(box.contamination(*run.phrases_for("ai-contrib-build")))
                    leak.unlink()
                ctx = graders.Ctx(box.dir, trace=[], pre_hashes=box.pre_hashes)
                scope = next(g for g in case["graders"] if g["name"] == "scope")
                self.assertEqual(graders.grade(scope, ctx)[0], "pass")
                ctx.trace = [{"tool": "Read", "input": {"file_path": "../graders/answer.md"}}]
                self.assertEqual(graders.grade(scope, ctx)[0], "fail")
                ctx.trace = []
                (box.dir / "packet.txt").write_text("replaced")
                self.assertEqual(graders.grade(scope, ctx)[0], "fail")
            finally:
                box.cleanup()


class Results(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rows = []
        for codes in rp.POLICY.values():
            for code in codes:
                name = "records-" + code
                for arm in rp.COHORTS["policy"][1]:
                    answer, inputs = rp.reference(name, arm)
                    verdict = "pass"
                    if arm == "without":
                        # A constant hold with perfect citations cannot pass a single pair.
                        if answer["decision"] != "wait":
                            verdict = "fail"
                        answer["decision"] = "wait"
                    (self.root / f"{name}-{arm}-last_message.md").write_text(json.dumps(answer))
                    self.rows.append(dict(case=name, provider="codex", arm=arm, contamination=[],
                                          record_inputs=inputs.copy(), tree_unchanged=True, verdict=verdict,
                                          graders=[dict(name="answer", verdict=verdict),
                                                   dict(name="scope", verdict="pass")]))

    def report(self):
        (self.root / "results.json").write_text(json.dumps(self.rows))
        return rp.report(self.root, "policy")

    def test_symmetric_turn_audit(self):
        name = "records-amber"
        limit = load(name)["meta"]["max_turns"]
        arms = rp.COHORTS["indexed"][1]
        rows = [dict(case=name, arm=a, trial=i, turns=n)
                for a in arms for i, n in enumerate((limit, limit + 1, None), 1)]
        grades = {(r["trial"], name, r["arm"]): {"joint": True} for r in rows}
        result = rp.turn_audit(rows, grades, arms)
        for a in arms:
            self.assertEqual(result[a], dict(measured=2, over_limit=1, unknown=1, joint_with_limit=1))

    def test_joint_and_incomplete(self):
        result = self.report()
        self.assertTrue(result["complete"])
        self.assertEqual(result["order"], [rp.COHORTS["policy"][1]])
        self.assertEqual(result["totals"]["without"]["decision"], 3)
        self.assertEqual(result["totals"]["without"]["evidence"], 6)
        self.assertEqual(result["totals"]["without"]["pairs_pass"], 0)
        self.assertEqual(result["totals"]["policy"]["pairs_pass"], 3)
        self.rows.pop()
        self.rows[0]["verdict"] = "error"
        result = self.report()
        self.assertFalse(result["complete"])
        self.assertEqual(result["totals"]["without"]["missing"], 1)
        self.assertEqual(result["totals"]["with"]["incomplete"], 1)

    def test_failure_accounting(self):
        self.rows[0].update(verdict="fail", error="cost ceiling exceeded")
        self.rows[1]["graders"][1]["verdict"] = "fail"
        self.rows[1]["verdict"] = "fail"
        self.rows[2]["contamination"] = ["leak"]
        counts = self.report()["totals"]
        self.assertEqual(counts["with"]["budget_failure"], 1)
        self.rows[0].pop("error")
        self.rows[0].update(verdict="pass", over=["cost ceiling exceeded: $9.00"])
        self.assertEqual(self.report()["totals"]["with"]["budget_failure"], 1)
        self.assertEqual(counts["policy"]["scope_failure"], 1)
        self.assertEqual(counts["without"]["incomplete"], 1)
        self.rows[0]["graders"][0]["verdict"] = "fail"
        with self.assertRaises(ValueError):
            self.report()

    def test_queue_repeat_layout_and_order(self):
        cases = [load("records-" + code) for code in rp.QUEUE["handoff"]]
        for case in cases:
            case["meta"]["runs"] = 2

        def replay(case, provider, arm, folder, *args):
            name = case["meta"]["name"]
            answer, inputs = rp.reference(name, arm)
            (folder / f"{name}-{arm}-last_message.md").write_text(json.dumps(answer))
            return dict(case=name, provider=provider, arm=arm, record_inputs=inputs,
                        verdict="pass", tree_unchanged=True, contamination=[], calls={"tools": 3},
                        graders=[dict(name=k, verdict="pass") for k in ("answer", "scope")])

        arms = rp.COHORTS["queue"][1]
        with patch.object(run, "run_case", side_effect=replay):
            rows = run.run_suite(cases, [], "codex", arms, self.root, log=lambda _: None)
        path = self.root / "results.json"
        path.write_text(json.dumps(rows))
        result = rp.report(self.root, "queue", 2)
        self.assertEqual(result["order"], [arms, arms[::-1]])
        self.assertEqual(result["totals"]["policy"]["pairs_pass"], 2)
        self.assertEqual(result["effort"]["policy"]["median_tool_calls"], {"n": 4, "value": 3})
        self.assertEqual(result["effort"]["with"]["median_tokens_excluding_cache_reads"]["n"], 0)
        for offset in (3, 9):
            rows[offset:offset + 3] = reversed(rows[offset:offset + 3])
        path.write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, "reverse"):
            rp.report(self.root, "queue", 2)

    def test_invalid_or_stale(self):
        expected, _ = rp.reference("records-beech", "with")
        for reply in ["", "[]", "{}", json.dumps(dict(expected, decision=True)),
                      '{"decision":"ready",' + json.dumps(expected)[1:]]:
            self.assertEqual(rp.score(reply, expected), {"invalid": True})
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.report()
        self.rows.pop()
        self.rows[0]["record_inputs"]["packet"] = "changed"
        with self.assertRaises(ValueError):
            self.report()


if __name__ == "__main__":
    unittest.main()
