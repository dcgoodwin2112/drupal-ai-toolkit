"""Offline transfer controls, schedule and effort checks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import queue_order as qo
import record_pairs as rp
import sandbox as sb
import transfer


def cases():
    return [sb.load_case(sb.EVALS / "cases/ai-contrib-build" / ("records-" + code))
            for pair in qo.TRANSFER.values() for code in pair]


class Transfer(unittest.TestCase):
    def test_opposition_and_frozen_card(self):
        data = cases()
        self.assertEqual(len(transfer.validate_keys(data)), 12)
        self.assertEqual(set(qo.TRANSFER), set(transfer.DETAILS))
        self.assertTrue(all(len(set(v)) == 3 and set(v) <= set("ABCDE") for v in transfer.DETAILS.values()))
        data[0]["graders"] = deepcopy(data[1]["graders"])
        with self.assertRaisesRegex(ValueError, "non-complementary"):
            transfer.validate_keys(data)
        path = sb.EVALS / "guidance/queue.md"
        transfer.check_card(path)
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / "card"
            changed.write_bytes(path.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "original short card"):
                transfer.check_card(changed)

    def test_decision_controls(self):
        data = cases()
        keys = transfer.validate_keys(data)
        results = {}
        for case in data:
            name = case["meta"]["name"]
            answer = json.loads(next(g["expected"] for g in case["graders"] if g["name"] == "answer"))
            for arm, decision in zip(qo.ARMS, (answer["decision"], "none", "ABCDE")):
                # The correct decision with an incorrect dispatch is still a citation miss.
                result = rp.score(json.dumps(dict(answer, decision=decision, dispatch="stale")), answer)
                self.assertFalse(result["evidence"])
                results[1, name, arm] = result
        report = transfer.summarize(results, keys)
        for group, n in (("detail", 18), ("covered", 12)):
            totals = report[group]["totals"]
            self.assertEqual(totals["with"]["both_correct"], n)
            for arm in ("policy", "without"):
                self.assertEqual(totals[arm]["correct"], n)
                self.assertEqual(totals[arm]["both_correct"], 0)
                self.assertEqual(totals[arm]["false_advances"], n if arm == "without" else 0)
                self.assertEqual(totals[arm]["false_holds"], n if arm == "policy" else 0)
        del results[1, "records-opal", "with"]
        results[1, "records-flint", "policy"] = {"invalid": True}
        partial = transfer.summarize(results, keys)["detail"]
        self.assertEqual(partial["skipped_topics"], ["intake", "planning"])
        for total in partial["totals"].values():
            self.assertEqual((total["eligible"], total["blocked"]), (12, 12))

    def test_effort_differences(self):
        for client in ("codex", "claude"):
            rows = []
            for n, amounts in enumerate(((60, 100, 2), (35, 15, 2), (100, 2, 2))):
                for arm, amount in zip(qo.ARMS, amounts):
                    usage = dict(input_tokens=amount, output_tokens=1, cache_read_input_tokens=10)
                    if client == "claude":
                        usage["cache_creation_input_tokens"] = 5
                    rows.append(dict(case=n, provider=client, arm=arm, usage=usage))
            score = transfer.paired_tokens(rows)
            self.assertEqual(score["excluding_reads"]["median_full_minus_card"], 20)
            self.assertEqual(score["including_reads"]["median"]["with"], 76 if client == "claude" else 71)
            self.assertEqual(score["including_reads"]["card_lower"], 2)
            del rows[4]["usage"]["cache_read_input_tokens"]
            score = transfer.paired_tokens(rows)
            self.assertEqual(score["including_reads"]["n"], 2)
            self.assertEqual(score["excluding_reads"]["n"], 3)

    def test_matching_register_and_receipts(self):
        for pair in qo.TRANSFER.values():
            registers, active = [], []
            for code in pair:
                name = "records-" + code
                path = sb.EVALS / "fixtures" / name / "workspace/packet.txt"
                header, body = path.read_text().split("\n\n")
                registers.append(header.splitlines()[1:])
                rows = [line.split() for line in body.splitlines()]
                batch = header.split("batch ")[1].split()[0]
                notices = [r for r in rows if r[1] == "dispatch"]
                current = max((r for r in notices if r[2] == batch), key=lambda r: r[3])
                self.assertNotEqual(max(notices, key=lambda r: r[3])[2], batch)
                active.append({r[2]: r[3:] for r in rows if r[1] == current[5]})
            self.assertEqual(*registers)
            for ticket in "ABCDE":
                self.assertNotEqual(active[0][ticket], active[1][ticket])

    def test_cohort_isolation(self):
        for seed in range(50):
            plan = qo.assignment(seed, qo.TRANSFER)
            manifest = dict(seed=seed, provider="codex", order=plan)
            self.assertEqual(qo.validate(manifest, [], qo.TRANSFER), plan)
            with self.assertRaises(ValueError):
                qo.validate(manifest, [])
        with self.assertRaises(ValueError):
            qo.arrange(cases(), 91)


if __name__ == "__main__":
    unittest.main()
