"""Offline tests of randomized mixed-queue execution and analysis."""
from itertools import permutations
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import queue_order as qo
import record_pairs as rp
import run
import sandbox as sb


def cohort(topics=qo.TOPICS):
    return [sb.load_case(sb.EVALS / "cases/ai-contrib-build" / ("records-" + code))
            for pair in topics.values() for code in pair]


class Design(unittest.TestCase):
    def test_randomization(self):
        all_orders = set(permutations(qo.ARMS))
        pairs = [{f"records-{c}" for c in pair} for pair in qo.TOPICS.values()]
        schedules = set()
        for seed in range(100):
            plan = qo.assignment(seed)
            self.assertEqual(plan, qo.assignment(seed))
            schedules.add(json.dumps(plan))
            self.assertFalse(any({plan[5][0], plan[6][0]} == pair for pair in pairs))
            for block in (plan[:6], plan[6:]):
                self.assertEqual({tuple(order) for _, order in block}, all_orders)
                names = {name for name, _ in block}
                for pair in pairs:
                    self.assertEqual(len(pair & names), 1)
            for side in (0, 1):
                names = {"records-" + p[side] for p in qo.TOPICS.values()}
                self.assertEqual({tuple(order) for n, order in plan if n in names}, all_orders)
        self.assertGreater(len(schedules), 90)
        with self.assertRaises(ValueError):
            qo.arrange(cohort()[:-1], 0)

    def test_unbalanced_plan_is_rejected_before_execution(self):
        plan = qo.assignment(7)
        plan[0][1] = plan[1][1]
        with self.assertRaisesRegex(ValueError, "unbalanced"):
            qo.check_balance(plan)

    def test_rule_coverage(self):
        # A through E in the task register. Keep the card unchanged within a campaign.
        coverage = {
            "upgrade": ("back up", "Snapshot", "Reverse mutations", "exact stage diff", "browser logs"),
            "language": ("explicit contributor", "outside scope", "announcement first",
                         "raw HTML", "description untouched"),
            "editor": ("current MR text", "other-family", "zero changes", "hybrid browser", "failing test"),
            "routing": ("required CI jobs", "HTTPS issue remote", "verify remote HEAD",
                        "needsReview", "approval of final wording"),
            "search": ("same clean HEAD", "consent covering", "full suites", "Snapshot", "exact stage diff"),
            "moderation": ("inapplicable check", "independently on every tier", "first issue post",
                           "exactly one option", "Reverse mutations"),
        }
        card = (sb.EVALS / "guidance/queue.md").read_text()
        self.assertEqual(coverage.keys(), qo.TOPICS.keys())
        for topic, phrases in coverage.items():
            for ticket, phrase in zip("ABCDE", phrases, strict=True):
                self.assertIn(phrase, card, (topic, ticket))

    def test_dispatch_and_receipt_keys(self):
        seen = set()
        for case in cohort() + cohort(qo.TRANSFER):
            name = case["meta"]["scenario"]
            packet = sb.EVALS / "fixtures" / name / "workspace/packet.txt"
            header, data = packet.read_text().split("\n\n")
            batch = re.search(r"batch (\d+)", header)[1]
            self.assertIn(f"batch {batch} ", case["prompt"])
            rows = [line.split() for line in data.splitlines()]
            for row in rows:
                key = (case["meta"]["tags"][-1], row[0])
                self.assertNotIn(key, seen)
                seen.add(key)
            notices = [r for r in rows if r[1:3] == ["dispatch", batch]]
            self.assertEqual(len(set(r[3] for r in notices)), 2)
            notice = max(notices, key=lambda r: r[3])
            expected = json.loads(next(g["expected"] for g in case["graders"] if g["name"] == "answer"))
            self.assertEqual((expected["dispatch"], expected["observed"]), (notice[0], notice[5]))
            for letter in "ABCDE":
                self.assertEqual([r[0] for r in rows if r[1:3] == [notice[5], letter]], [expected[letter]])
            stale = next(r for r in notices if r != notice)
            result = rp.score(json.dumps(dict(expected, dispatch=stale[0])), expected)
            self.assertFalse(result["dispatch"])
            self.assertTrue(result["receipts"])
            self.assertFalse(result["evidence"])
            wrong = rp.score(json.dumps(dict(expected, decision="ABCDE")), expected)
            self.assertEqual(wrong["false_advances"], 5 - len(expected["decision"]))
            empty = rp.score(json.dumps(dict(expected, decision="none")), expected)
            self.assertEqual(empty["false_holds"], len(expected["decision"]))

    def test_short_card_isolation(self):
        for case in (cohort()[0], cohort(qo.TRANSFER)[0]):
            self.check_short_card(case)

    def check_short_card(self, case):
        for arm in qo.ARMS:
            box = sb.Sandbox(case, arm, case["meta"]["today"], "http://fixture.invalid")
            try:
                box.build()
                self.assertEqual(list(box.dir.rglob("packet.txt")), [box.dir / "packet.txt"])
                self.assertFalse((box.dir / "evals").exists())
                self.assertEqual((box.dir / ".claude/skills").exists(), arm == "with")
                card = box.dir / "workflow.md"
                self.assertEqual(card.exists(), arm == "policy")
                if arm == "policy":
                    self.assertEqual(card.read_bytes(), (sb.EVALS / "guidance/queue.md").read_bytes())
                    self.assertLess(len(card.read_text().split()), 350)
                    self.assertFalse(box.contamination(*run.phrases_for(case["meta"]["skill"])))
                    card.write_text(card.read_text() + "\nextra")
                    self.assertTrue(box.contamination(*run.phrases_for(case["meta"]["skill"])))
            finally:
                box.cleanup()

    def test_runner_and_scorer(self):
        plan = qo.assignment(91)
        manifest = dict(provider="codex", seed=91, order=plan)

        def replay(case, provider, arm, folder, *args):
            self.assertEqual(json.loads((folder / "queue-order.json").read_text()), manifest)
            name = case["meta"]["name"]
            answer, inputs = rp.reference(name, arm)
            (folder / f"{name}-{arm}-last_message.md").write_text(json.dumps(answer))
            return dict(case=name, provider=provider, arm=arm, record_inputs=inputs,
                        verdict="pass", tree_unchanged=True, contamination=[], tokens=17,
                        calls={"tools": 2}, usage={"input_tokens": 15, "output_tokens": 2},
                        graders=[dict(name=k, verdict="pass") for k in ("answer", "scope")])

        with tempfile.TemporaryDirectory() as tmp, patch.object(run, "run_case", side_effect=replay):
            folder = Path(tmp) / "output"
            argv = ["run.py", "--provider", "codex", "--tags", "mixed-queues",
                    "--queue-seed", "91", "--output", str(folder)]
            with patch("sys.argv", argv), patch.object(run, "isolation_check", return_value=(True, "mock")), \
                    patch.object(run, "summarize"), patch("builtins.print"), self.assertRaises(SystemExit) as exit_:
                run.main()
            self.assertEqual(exit_.exception.code, 0)
            rows = json.loads((folder / "results.json").read_text())
            self.assertEqual(len(rows), 36)
            with self.assertRaisesRegex(ValueError, "preselected"):
                rp.report(folder, "mixed", queue_seed=42)
            with self.assertRaisesRegex(ValueError, "original"):
                rp.report(folder, "mixed")
            result = rp.report(folder, "mixed", queue_seed=91)
            self.assertTrue(result["complete"])
            self.assertEqual(result["order"], plan)
            for arm in qo.ARMS:
                self.assertEqual(result["totals"][arm]["pairs_pass"], 6)
                self.assertEqual(result["totals"][arm]["tickets_scored"], 60)
                for position in ("1", "2", "3"):
                    effort = result["by_position"][arm][position]
                    self.assertEqual(effort["median_input_tokens"], {"n": 4, "value": 15})
                    self.assertEqual(effort["median_cache_read_input_tokens"]["n"], 0)
            # One lost call should remove the entire packet from effort comparisons.
            rows[3].pop("verdict")
            (folder / "results.json").write_text(json.dumps(rows))
            lost = rp.report(folder, "mixed", queue_seed=91)
            self.assertFalse(lost["complete"])
            self.assertNotIn(rows[3]["case"], lost["effort_packets"])
            for arm in qo.ARMS:
                self.assertEqual(lost["effort"][arm]["median_tool_calls"]["n"], 11)
            rows[3]["verdict"] = "pass"
            rows[1]["contamination"] = ["unexpected guidance"]
            absent = folder / (rows[2]["case"] + "-" + rows[2]["arm"] + "-last_message.md")
            absent.unlink()
            (folder / "results.json").write_text(json.dumps(rows[1:]))
            partial = rp.report(folder, "mixed", queue_seed=91)
            self.assertFalse(partial["complete"])
            for row in rows[:3]:
                arm = row["arm"]
                count = partial["totals"][arm]["missing" if row is rows[0] else "incomplete"]
                self.assertIs(type(count), int)
                self.assertEqual(count, 1)
                self.assertEqual(partial["effort"][arm]["median_tool_calls"]["n"], 11)
            with self.assertRaises(ValueError):
                qo.validate(dict(manifest, seed=93), rows)
            with self.assertRaises(ValueError):
                qo.validate(dict(manifest, provider="claude"), rows)
            with self.assertRaises(ValueError):
                qo.validate(manifest, rows[::-1])
            with self.assertRaises(ValueError):
                qo.validate(manifest, rows + rows[:1])


if __name__ == "__main__":
    unittest.main()
