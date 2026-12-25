"""Offline regression checks for the indexed queue comparison."""
import json
from pathlib import Path
import tempfile
import re
import unittest
from unittest.mock import patch
from itertools import permutations

import guidance_index as gi
import index_reads
import queue_order as qo
import run
import sandbox as sb
import transfer


class Guidance(unittest.TestCase):
    def test_schedule(self):
        for seed in range(100):
            plan = qo.assignment(seed, qo.INDEXED)
            self.assertEqual(len(set(n for n, _ in plan)), 18)
            for start in (0, 6, 12):
                block = plan[start:start + 6]
                self.assertEqual({tuple(order) for _, order in block}, set(permutations(qo.INDEX_ARMS)))
            for pair in qo.HOLDOUT.values():
                indices = [i for i, (name, _) in enumerate(plan) if name.removeprefix("records-") in pair]
                self.assertEqual(indices[1] - indices[0], 3)
                self.assertGreaterEqual(indices[0], 12)
            old = dict(seed=seed, order=qo.assignment(seed, qo.TRANSFER), provider="codex")
            with self.assertRaises(ValueError):
                qo.validate(old, [], qo.INDEXED)

    def test_source_and_freeze(self):
        docs = gi.render()
        self.assertLess(len(docs["workflow.md"].split()), 175)
        self.assertEqual(set(index_reads.SUPPORT), set(qo.INDEXED))
        for mapping in index_reads.SUPPORT.values():
            self.assertEqual(len(mapping.split()), 5)
            for name in mapping.split():
                self.assertIn("guide/" + name + ".md", docs["workflow.md"])
        for name, (source, headings, _) in gi.PAGES.items():
            page = docs["guide/" + name + ".md"]
            for heading in headings:
                self.assertIn("## " + heading, page)
            for section in re.split(r"(?=^## )", page, flags=re.M)[1:]:
                self.assertIn(section, source.read_text())
        with patch.object(gi, "INTRO", gi.INTRO + " "), self.assertRaisesRegex(ValueError, "freeze"):
            gi.render()

    def test_rule_locations(self):
        # Anchors guard location drift. They do not prove correct interpretation.
        anchors = {
            "intake": ("further pages", "backup fails", "switching and testing",
                       "missing ranges", "first issue post"),
            "planning": ("public API", "independent verification or rollback", "Re-open A",
                         "command that settles it", "On every build tier"),
            "fix round": ("one commit per finding", "explicitly consented", "reply link",
                          "announcement approved at B", "design note to the author"),
            "verification": ("test fails at base", "composer spell", "Issue #<iid>",
                             "package Testing", "role on the stage diff"),
            "integration": ("concrete input per fix area", "cap two rounds", "MR text",
                            "hybrid browser pass", "Not covered"),
            "publication": ("across the matrix", "no second statement", "fetch the note id",
                            "no `backup/` refs", "final comment text"),
            "migration": ("config transform", "only contributor", "seed + snapshot",
                          "MANUAL-TESTS.md", "when nothing is executable"),
            "release": ("only when the user says", "signature status", "Never merge",
                        "exactly the ids that ran", "wrote most of the diff"),
            "follow-up": ("mutation result, lint, review outcome", "other family), then",
                          "Only stage reviewed", "last reviewed SHA", "citing review F-ids"),
        }
        pages = gi.render()
        self.assertEqual(set(anchors), set(qo.INDEXED))
        for topic, phrases in anchors.items():
            for name, phrase in zip(index_reads.SUPPORT[topic].split(), phrases, strict=True):
                self.assertIn(phrase, pages[f"guide/{name}.md"], (topic, name, phrase))

    def test_matched_accounting(self):
        cases = [sb.load_case(sb.EVALS / "cases/ai-contrib-build" / ("records-" + code))
                 for pair in qo.INDEXED.values() for code in pair]
        keys = transfer.validate_keys(cases, qo.INDEXED)
        results = {}
        for name, eligible in keys.items():
            for arm in qo.INDEX_ARMS:
                # The index control always advances. The card always holds.
                choices = {"with": eligible, "policy": "", "index": "ABCDE"}
                results[1, name, arm] = dict(tickets_scored=5, **{
                    "ticket_" + k: (k in eligible) == (k in choices[arm]) for k in "ABCDE"})
        report = transfer.summarize(results, keys, qo.INDEX_ARMS, holdout=True)["holdout"]
        self.assertEqual(report["totals"]["with"]["both_correct"], 15)
        self.assertEqual(report["totals"]["index"]["false_advances"], 15)
        self.assertEqual(report["totals"]["policy"]["false_holds"], 15)
        del results[1, "records-brass", "index"]
        missing = transfer.summarize(results, keys, qo.INDEX_ARMS, holdout=True)["holdout"]
        self.assertEqual(missing["skipped_topics"], ["release"])
        self.assertEqual(missing["totals"]["with"]["both_correct"], 10)
        rows = [dict(provider="codex", case="a", arm=a,
                     usage=dict(input_tokens=n, output_tokens=2, cache_read_input_tokens=c))
                for a, n, c in (("with", 30, 20), ("index", 20, 40), ("policy", 14, 11))]
        tokens = transfer.paired_tokens(rows, qo.INDEX_ARMS)
        self.assertEqual(tokens["excluding_reads"]["median_full_minus_index"], 10)
        self.assertEqual(tokens["including_reads"]["median_full_minus_index"], -10)
        self.assertEqual(transfer.paired_tokens(rows[:-1], qo.INDEX_ARMS)["including_reads"]["n"], 0)

    def test_isolation(self):
        case = sb.load_case(sb.EVALS / "cases/ai-contrib-build/records-brass")
        for arm in qo.INDEX_ARMS:
            box = sb.Sandbox(case, arm, case["meta"]["today"], "http://fixture.invalid")
            try:
                box.build()
                self.assertEqual((box.dir / ".claude/skills").exists(), arm == "with")
                self.assertEqual((box.dir / "contributions/reference/tooling.md").exists(), arm == "with")
                self.assertEqual((box.dir / "guide").exists(), arm == "index")
                self.assertEqual((box.dir / "workflow.md").exists(), arm != "with")
                self.assertFalse((box.dir / "evals").exists())
                if arm != "with":
                    check = run.phrases_for(case["meta"]["skill"])
                    self.assertEqual(box.contamination(*check), [])
                if arm == "index":
                    page = box.dir / "guide/intake.md"
                    page.write_text(page.read_text()[:-1])
                    self.assertTrue(box.contamination(*check))
                    page.unlink()
                    self.assertTrue(box.contamination(*check))
            finally:
                box.cleanup()

    def test_requests(self):
        root = "/var/folders/fixture"
        path = "/private" + root + "/guide/stage.md"
        for failed in (True, False):
            block = dict(type="tool_use", name="Read", id="id", input=dict(file_path=path))
            result = dict(type="tool_result", tool_use_id="id", is_error=failed, content="private")
            events = [dict(type=role, message=dict(content=[item]))
                      for role, item in (("assistant", block), ("user", result))]
            trace = run.parse_claude_events("\n".join(map(json.dumps, events)))["trace"]
            self.assertNotIn("private", str(trace[0].get("content")))
            self.assertEqual(index_reads.full_requests(trace, root), set() if failed else {"guide/stage.md"})
            trace[0]["input"]["limit"] = 4
            self.assertFalse(index_reads.full_requests(trace, root))

        def shell(cmd, exit_code=0):
            event = dict(tool="Bash", input={"command": cmd}, status="completed", exit_code=exit_code)
            return index_reads.full_requests([event], root)

        self.assertEqual(shell("/bin/zsh -c 'cat workflow.md ./guide/setup.md " + path + "'"),
                         {"workflow.md", "guide/setup.md", "guide/stage.md"})
        self.assertFalse(shell("cat guide/stage.md", 1))
        for cmd in ("head guide/stage.md", "cat ../guide/stage.md", "cat /other/guide/stage.md",
                    "grep text guide/intake.md", "cat guide/*.md", "cat workflow.md; true",
                    "sed -n 1p guide/stage.md", "cat guide/stage.md | head"):
            self.assertFalse(shell(cmd))

    def test_claude_shell_status(self):
        for failed in (True, False):
            call = dict(type="tool_use", name="Bash", id="read", input=dict(command="cat guide/plan.md"))
            result = dict(type="tool_result", tool_use_id="read", is_error=failed)
            events = [dict(type=role, message=dict(content=[item]))
                      for role, item in (("assistant", call), ("user", result))]
            trace = run.parse_claude_events("\n".join(map(json.dumps, events)))["trace"]
            self.assertEqual(index_reads.full_requests(trace, "/tmp", "claude"),
                             set() if failed else {"guide/plan.md"})
            self.assertFalse(index_reads.full_requests(trace, "/tmp", "codex"))
            trace[0]["exit_code"] = 1
            self.assertFalse(index_reads.full_requests(trace, "/tmp", "claude"))

    def test_trace_integrity(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            path = folder / "records-brass-index-trace.json"
            path.write_text("[]")
            row = dict(arm="index", case="records-brass", workspace=work, trace_sha256=sb.sha256(path))
            report = index_reads.audit(folder, [row])["records-brass"]
            self.assertFalse(report["index_read"])
            self.assertEqual(set(report["primary_unconfirmed"]), {"policy", "publish", "approval", "posting"})
            path.write_text("[{}]")
            with self.assertRaisesRegex(ValueError, "changed index trace"):
                index_reads.audit(folder, [row])


if __name__ == "__main__":
    unittest.main()
