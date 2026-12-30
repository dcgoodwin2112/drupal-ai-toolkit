#!/usr/bin/env python3
"""Offline tests for runlog.py segmentation, counting and output. Run: python3 scripts/contrib/test_runlog.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runlog  # noqa: E402
import copilot_runlog

SID = "11111111-2222-3333-4444-555555555555"
_n = [0]


def _uuid():
    _n[0] += 1
    return "u%04d" % _n[0]


def _ts(i):
    return "2026-09-08T10:%02d:00.000Z" % i


def human(text, i=0):
    return {"type": "user", "message": {"role": "user", "content": text}, "uuid": _uuid(), "timestamp": _ts(i), "sessionId": SID, "isSidechain": False}


def meta(text="Base directory for this skill: x", i=0):
    return dict(human(text, i), isMeta=True)


def load(skill, i=0):
    """The meta record Claude Code inserts on every skill invocation (verified 2026-09-04)."""
    return meta("Base directory for this skill: /Users/x/Sites/repo/.claude/skills/" + skill, i)


def compaction(i=0):
    return dict(human("summary", i), isCompactSummary=True)


def asst(content, req, skill=None, stop="tool_use", i=0, sidechain=False, msg_id=None):
    return {"type": "assistant", "requestId": req, "attributionSkill": skill, "uuid": _uuid(), "timestamp": _ts(i), "sessionId": SID, "isSidechain": sidechain,
            "message": {"id": msg_id or "msg_" + req, "role": "assistant", "content": content, "stop_reason": stop,
                        "usage": {"input_tokens": 1, "output_tokens": 10, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5}}}


def tool(name, inp=None, req="r1", skill=None, i=0, sidechain=False):
    return asst([{"type": "tool_use", "id": "t" + _uuid(), "name": name, "input": inp or {"command": "ls"}}], req, skill, i=i, sidechain=sidechain)


def result(i=0):
    return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]}, "uuid": _uuid(), "timestamp": _ts(i), "sessionId": SID, "isSidechain": False}


def text(req, skill=None, stop="end_turn", i=0):
    return asst([{"type": "text", "text": "done"}], req, skill, stop=stop, i=i)


def skill_run(skill, n=3, req_prefix="r", start=1, stop="end_turn", invoke=True):
    """n Bash calls attributed to the skill, then a final text; one requestId per call. invoke=False continues an invocation."""
    recs = [load(skill, i=start)] if invoke else []
    for k in range(n):
        recs += [tool("Bash", req="%s%d" % (req_prefix, k), skill=skill, i=start + k), result(i=start + k)]
    recs.append(text(req_prefix + "end", skill, stop=stop, i=start + n))
    return recs


def write(tmp, recs, name="s.jsonl", trailing=""):
    p = Path(tmp) / name
    p.write_text("".join(json.dumps(r) + "\n" for r in recs) + trailing)
    return p


def newest_path(out):
    return sorted(f.relative_to(out) for f in out.rglob("*.json"))[0]


class CopilotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "runs"

    def event(self, kind, **fields):
        event = dict(sessionId=SID, timestamp=1788861600000, **fields)
        copilot_runlog.handle(kind, event, self.out, self.root)

    def test_skill_run_private_and_reportable(self):
        self.event("prompt", prompt="/ai-contrib-plan private-text")
        self.event("tool", toolName="skill", toolArgs='{"skill":"ai-contrib-build"}')
        self.event("tool", toolName="bash", toolArgs={"command": "private-text contributions/issues/3500007/PLAN.md"})
        self.event("stop")
        self.event("stop")
        path, = self.out.glob("*/*.json")
        self.assertNotIn("private-text", path.read_text())
        self.assertNotIn(SID, path.read_text())
        rec = json.loads(path.read_text())
        self.assertEqual(rec["tool_calls"], {"skill": 1, "bash": 1})
        self.assertEqual(rec["items_touched"], {"3500007": 1})
        sprint = int(path.parent.name.split("-")[-1])
        self.assertIn("ai-contrib-plan\t1\t", runlog.summarize(sprint, self.out))
        self.assertIn("3500007\t1\tai-contrib-plan\t1\t2\t-\t-\t-", runlog.summarize(sprint, self.out, items=True))
        self.assertIn("ai-contrib-plan\t-\t-\t1\t1\t-\t-", runlog.summarize(sprint, self.out, models=True))

    def test_ignore_unrelated_and_reset_unfinished_turn(self):
        self.event("prompt", prompt="Discuss /ai-contrib-log")
        self.event("tool", toolName="bash", toolArgs={})
        self.assertFalse(self.out.exists())
        self.event("tool", toolName="skill", toolArgs={"skill": "ai-sprint-hours"})
        self.event("prompt", prompt="Unrelated work")
        self.event("stop")
        self.assertFalse(list(self.out.rglob("*.json")))

    def test_only_explicit_turns_count_and_failed_skills_do_not_activate(self):
        self.event("failure", toolName="skill", toolArgs={"skill": "ai-contrib-review"}, error="private")
        self.assertFalse(self.out.exists())
        self.event("prompt", prompt="/ai-contrib-build 3500007")
        self.event("failure", toolName="skill", toolArgs={"skill": "ai-contrib-review"}, error="private")
        self.event("stop")
        self.event("prompt", prompt="Approved, continue")
        self.event("tool", toolName="bash", toolArgs={})
        self.event("stop")
        path, = self.out.glob("*/*.json")
        record = json.loads(path.read_text())
        self.assertEqual(record["skill"], "ai-contrib-build")
        self.assertEqual(record["tool_calls"], {"skill": 1})
        self.assertEqual(record["budget"]["observed"], 1)
        self.assertNotIn("private", path.read_text())
        sprint = int(path.parent.name.split("-")[-1])
        for options in ({}, {"models": True}, {"items": True}):
            report = runlog.summarize(sprint, self.out, **options)
            self.assertIn("\tcount_coverage\tclient", report)
            self.assertIn("\tlower_bound\tcopilot", report)

    def test_retro_running_evals_appears_in_summary(self):
        self.event("prompt", prompt="/ai-sprint-retro")
        self.event("tool", toolName="bash", toolArgs={"command": "python3 evals/run.py --tags quick"})
        self.event("stop")
        self.assertIn("ai-sprint-retro\t1\t", runlog.summarize(18, self.out, self.root))

    def test_issue_work_uses_completed_turn_for_eval_threshold(self):
        for calls, evals, expected in ((4, 1, False), (5, 1, True), (8, 2, False)):
            with self.subTest(calls=calls, evals=evals):
                self.out = self.root / str(calls)
                self.event("prompt", prompt="/ai-contrib-build")
                for _ in range(evals):
                    self.event("tool", toolName="view", toolArgs={"path": "evals/run.py"})
                for _ in range(calls - evals):
                    self.event("tool", toolName="view", toolArgs={"path": "contributions/issues/3500007/PLAN.md"})
                self.event("stop")
                path, = self.out.glob("*/*.json")
                self.assertIs(json.loads(path.read_text())["live"], expected)

    def test_subagent_and_eval_events_do_not_affect_active_turn(self):
        self.event("prompt", prompt="/ai-contrib-review")
        self.event("tool", toolName="bash", agentId="child")
        with patch.dict(os.environ, EVAL_DDEV_DIR=str(self.root)):
            self.event("tool", toolName="bash")
            self.event("stop")
        self.event("tool", toolName="view")
        self.event("stop")
        path, = self.out.glob("*/*.json")
        self.assertEqual(json.loads(path.read_text())["tool_calls"], {"view": 1})

    def test_unknown_models_are_separate_by_client(self):
        legacy = dict(skill="ai-contrib-build", turns=3, tokens={"output": 20, "cache_read": 5})
        copilot = dict(legacy, client="copilot", turns=1, tokens=None)
        header, claude_row, copilot_row = runlog.by_model([legacy, copilot]).splitlines()
        self.assertTrue(header.endswith("\tclient"))
        self.assertIn("\t1\t3\t20\t5\t", claude_row)
        self.assertTrue(claude_row.endswith("\tclaude"))
        self.assertIn("\t1\t1\t-\t-\t", copilot_row)
        self.assertTrue(copilot_row.endswith("\tlower_bound\tcopilot"))


class SegmentationTests(unittest.TestCase):
    def runs_of(self, recs):
        return [(r["skill"], r["interruptions"], r["truncated"], len([o for o in r["records"] if o.get("type") == "assistant"])) for r in runlog.runs(recs)]

    def test_two_invocations_of_one_skill_are_two_runs(self):
        recs = [human("radar")] + skill_run("ai-sprint-radar", start=1) + [human("unrelated", 10), text("x", i=10), human("radar again", 20)] + skill_run("ai-sprint-radar", req_prefix="q", start=20)
        self.assertEqual([r[0] for r in self.runs_of(recs)], ["ai-sprint-radar", "ai-sprint-radar"])
        self.assertEqual(len(runlog.runs(recs)), 2)

    def test_two_skills_in_separate_segments(self):
        recs = [human("a")] + skill_run("ai-contrib-log") + [human("b", 10)] + skill_run("ai-sprint-radar", req_prefix="q", start=10)
        self.assertEqual([r[0] for r in self.runs_of(recs)], ["ai-contrib-log", "ai-sprint-radar"])
        self.assertEqual([r[1] for r in self.runs_of(recs)], [0, 0])

    def test_second_skill_marker_inside_one_segment_splits_without_interruption(self):
        recs = [human("a")] + skill_run("ai-contrib-log", stop="tool_use") + skill_run("ai-sprint-radar", req_prefix="q", start=5)
        out = self.runs_of(recs)
        self.assertEqual([r[0] for r in out], ["ai-contrib-log", "ai-sprint-radar"])
        self.assertEqual([r[1] for r in out], [0, 0])

    def test_interruption_keeps_one_run(self):
        recs = [human("a")] + skill_run("ai-contrib-review", stop="tool_use") + [human("no, use the roster", 5)] + skill_run("ai-contrib-review", req_prefix="q", start=5, invoke=False)
        out = self.runs_of(recs)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][1], 1)
        self.assertIsNone(out[0][2])

    def test_pause_for_input_then_continue_is_one_run(self):
        # the log skill ends its turn to ask for hours; the answer continues the same invocation (no new load marker)
        recs = [human("log it")] + skill_run("ai-contrib-log", stop="end_turn") + [human("2h", 5)] + skill_run("ai-contrib-log", req_prefix="q", start=5, invoke=False)
        out = self.runs_of(recs)
        self.assertEqual([(r[0], r[1]) for r in out], [("ai-contrib-log", 1)])

    def test_two_completed_adjacent_invocations_are_two_runs(self):
        recs = [human("log it")] + skill_run("ai-contrib-log") + [human("log again", 5)] + skill_run("ai-contrib-log", req_prefix="q", start=5)
        out = self.runs_of(recs)
        self.assertEqual([(r[0], r[1]) for r in out], [("ai-contrib-log", 0), ("ai-contrib-log", 0)])
        recs = [human("log it")] + skill_run("ai-contrib-log", stop="tool_use") + skill_run("ai-contrib-log", req_prefix="q", start=5)  # re-invoked inside one segment
        self.assertEqual(len(self.runs_of(recs)), 2)

    def test_unattributed_segment_between_two_attributed_ones_ends_the_first(self):
        recs = [human("a")] + skill_run("ai-contrib-log") + [human("chat", 5), text("c", i=5), human("b", 10)] + skill_run("ai-contrib-log", req_prefix="q", start=10)
        self.assertEqual(len(self.runs_of(recs)), 2)

    def test_skill_tool_use_fallback_when_attribution_is_absent(self):
        recs = [human("a"), tool("Skill", {"skill": "ai-contrib-build"}, req="r0"), result(), tool("Bash", req="r1"), result(), tool("Bash", req="r2"), result(), text("r3")]
        out = self.runs_of(recs)
        self.assertEqual(out[0][0], "ai-contrib-build")

    def test_skill_tool_then_its_load_marker_is_one_invocation(self):
        # real shape (session 67e9d105, 2026-09-03): Skill tool use → tool result → meta load marker → the work
        recs = [human("a"), tool("Skill", {"skill": "ai-contrib-log"}, req="r0"), result(), load("ai-contrib-log")] + skill_run("ai-contrib-log", invoke=False)
        out = self.runs_of(recs)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][3], 5)  # Skill + 3 Bash + final text

    def test_reading_the_skill_file_is_a_load_marker(self):
        # headless eval sessions load the skill with Read (no meta marker, no attribution): the baselined retro run had exactly this shape
        recs = [human("a"), tool("Read", {"file_path": "/tmp/ws/.claude/skills/ai-sprint-retro/SKILL.md"}, req="r0"), result(),
                tool("Bash", req="r1"), result(), tool("Bash", req="r2"), result(), text("r3")]
        self.assertEqual(self.runs_of(recs)[0][0], "ai-sprint-retro")
        recs = [human("a"), tool("Bash", {"command": "cat .claude/skills/ai-contrib-log/SKILL.md"}, req="r0"), result(), tool("Bash", req="r1"), result(), tool("Bash", req="r2"), result(), text("r3")]
        self.assertEqual(self.runs_of(recs)[0][0], "ai-contrib-log")
        recs = [human("a"), tool("Read", {"file_path": "/tmp/ws/.claude/skills/update-config/SKILL.md"}, req="r0"), result(), tool("Bash", req="r1"), result(), text("r3")]
        self.assertEqual(self.runs_of(recs), [])  # untracked skill

    def test_a_marker_inside_a_sidechain_does_not_split_a_paused_run(self):
        recs = [human("a")] + skill_run("ai-contrib-log", stop="end_turn") + [human("2h", 5), dict(load("ai-contrib-log", 5), isSidechain=True)] + skill_run("ai-contrib-log", req_prefix="q", start=5, invoke=False)
        self.assertEqual([(r[0], r[1]) for r in self.runs_of(recs)], [("ai-contrib-log", 1)])

    def test_load_marker_without_attribution_still_opens_a_run(self):
        recs = [human("a"), load("ai-sprint-retro"), tool("Bash", req="r1"), result(), tool("Bash", req="r2"), result(), tool("Bash", req="r3"), result(), text("r4")]
        self.assertEqual(self.runs_of(recs)[0][0], "ai-sprint-retro")

    def test_compaction_truncates(self):
        recs = [human("a")] + skill_run("ai-sprint-radar", stop="tool_use") + [compaction(5), text("z", i=6)]
        out = self.runs_of(recs)
        self.assertEqual(out[0][2], "compaction")

    def test_eof_without_final_message_is_truncated(self):
        recs = [human("a")] + skill_run("ai-sprint-radar", stop="tool_use")
        self.assertEqual(self.runs_of(recs)[0][2], "eof")
        recs = [human("a")] + skill_run("ai-sprint-radar")
        self.assertIsNone(self.runs_of(recs)[0][2])

    def test_sidechain_records_are_counted_not_segmented(self):
        recs = [human("a")] + skill_run("ai-sprint-radar", stop="tool_use") + [tool("Bash", req="side", skill="ai-contrib-log", sidechain=True)] + [text("end", "ai-sprint-radar")]
        out = runlog.runs(recs)
        self.assertEqual(len(out), 1)
        self.assertEqual(runlog.build_record(out[0], SID)["subagent_records"], 1)


class RecordTests(unittest.TestCase):
    def test_counts_turns_as_messages_minus_one_and_files_under_repo_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "contributions").mkdir(); (root / "docs").mkdir()
            inside, outside = str(root / "docs" / "a.md"), str(Path(tmp).parent / "elsewhere.md")
            recs = [human("a"), tool("Bash", req="r1", skill="ai-contrib-log"), result(),
                    asst([{"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": inside}}], "r2", "ai-contrib-log"), result(),
                    asst([{"type": "tool_use", "id": "t2", "name": "Edit", "input": {"file_path": outside}}], "r2", "ai-contrib-log"), result(),
                    text("r3", "ai-contrib-log")]
            run = runlog.runs(recs)[0]
            rec = runlog.build_record(run, SID, root)
            self.assertEqual(rec["turns"], 3)  # 3 tool-call records + 1 text record − 1 = num_turns; request ids are not the unit
            self.assertEqual(rec["tool_calls"], {"Bash": 1, "Edit": 1, "Write": 1})
            self.assertEqual(rec["files_written"], ["docs/a.md"])
            self.assertEqual(rec["tokens"]["output"], 30)  # usage counted once per message id
            self.assertEqual(rec["budget"]["observed"], 3)

    def test_budget_breach_and_declared_from_skill_file(self):
        self.assertEqual(runlog.declared_budget("ai-contrib-log"), 12)
        self.assertEqual(runlog.declared_budget("ai-sprint-retro"), 35)  # the whole-retro total comes first in its budget text
        for per_phase_only in ("ai-contrib-review", "ai-contrib-build", "ai-sprint-radar", "no-such-skill"):
            self.assertIsNone(runlog.declared_budget(per_phase_only), per_phase_only)
        recs = [human("a")] + skill_run("ai-contrib-log", n=13)
        rec = runlog.build_record(runlog.runs(recs)[0], SID)
        self.assertTrue(rec["budget"]["breach"])
        rec = runlog.build_record(runlog.runs([human("a")] + skill_run("ai-contrib-review", n=40))[0], SID)
        self.assertEqual(rec["budget"], {"declared": None, "observed": 40, "breach": False})

    def test_sprint_dir_from_header_then_formula(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); (root / "contributions").mkdir()
            (root / "contributions" / "2026-sprint-17.md").write_text("# 2026Sprint17 — 2026-08-24 → 2026-09-06\n")
            import datetime as dt
            self.assertEqual(runlog.sprint_dir(dt.date(2026, 9, 1), root), "2026-sprint-17")
            self.assertEqual(runlog.sprint_dir(dt.date(2026, 9, 8), root), "2026-sprint-18")
            self.assertEqual(runlog.sprint_dir(dt.date(2025, 9, 8), root), "unknown-sprint")
            # A four-week sprint shifts every later window; count from the newest header, not the January anchor.
            (root / "contributions" / "2026-sprint-19.md").write_text("# 2026Sprint19 — 2026-09-21 → 2026-10-18\n")
            self.assertEqual(runlog.sprint_dir(dt.date(2026, 11, 1), root), "2026-sprint-20")
            self.assertEqual(runlog.sprint_dir(dt.date(2026, 11, 2), root), "2026-sprint-21")
            self.assertEqual(runlog.sprint_dir(dt.date(2026, 11, 16), root), "2026-sprint-22")
            (root / "contributions" / "2026-sprint-24.md").write_text("# 2026Sprint24 — 2026-12-14 → 2027-01-10\n")
            self.assertEqual(runlog.sprint_dir(dt.date(2027, 1, 5), root), "2026-sprint-24")
            self.assertEqual(runlog.sprint_dir(dt.date(2027, 1, 11), root), "2027-sprint-25")
            self.assertEqual(runlog.sprint_dir(dt.date(2027, 1, 25), root), "2027-sprint-26")

    def test_encoding_matches_claude_project_dir(self):
        self.assertEqual(runlog.encode_path("/Users/sample/Sites/toolkit"), "-Users-sample-Sites-toolkit")
        self.assertEqual(runlog.encode_path("/private/var/T/eval-x_y.z"), "-private-var-T-eval-x-y-z")
        self.assertTrue(str(runlog.transcript_dir("/a/b")).endswith("/.claude/projects/-a-b"))


class ExtractTests(unittest.TestCase):
    def test_extract_is_idempotent_and_atomic_while_the_file_grows(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            recs = [human("a")] + skill_run("ai-sprint-radar", stop="tool_use")
            p = write(tmp, recs, trailing='{"type": "assistant", "partial')
            first = runlog.extract(p, out)
            self.assertEqual(len(first), 1)
            self.assertEqual(json.loads(first[0].read_text())["truncated"], "eof")
            self.assertTrue(first[0].parent.name.endswith("sprint-18"))
            write(tmp, recs + [text("end", "ai-sprint-radar", i=9)])
            second = runlog.extract(p, out)
            self.assertEqual(first, second)
            self.assertIsNone(json.loads(second[0].read_text())["truncated"])
            self.assertEqual([f.name for f in out.rglob("*.json") if f.is_file()], [first[0].name])  # no temp file left
            self.assertEqual([f.name for f in out.rglob("*.tmp")], [])

    def test_an_older_snapshot_never_overwrites_a_newer_record_and_concurrent_writers_agree(self):
        import shutil
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            recs = [human("a")] + skill_run("ai-sprint-radar", stop="tool_use")
            old = write(tmp, recs, name="old.jsonl")
            new = write(tmp, recs + [text("end", "ai-sprint-radar", i=9)], name="new.jsonl")
            newest = json.loads(runlog.extract(new, out)[0].read_text())
            self.assertIsNone(newest["truncated"])
            self.assertEqual(runlog.extract(old, out), [])  # the hook fired on an earlier snapshot after scan already saw the complete run: nothing written
            self.assertEqual(json.loads(runlog.extract(new, out)[0].read_text()), newest)
            self.assertIsNone(json.loads((out / newest_path(out)).read_text())["truncated"])
            shutil.rmtree(out)
            errors = []

            def worker(p):
                try:
                    runlog.extract(p, out)
                except Exception as ex:  # noqa: BLE001
                    errors.append(ex)
            threads = [threading.Thread(target=worker, args=(p,)) for p in (new, old, new, old)]
            [t.start() for t in threads]; [t.join() for t in threads]
            self.assertEqual(errors, [])
            files = [f for f in out.rglob("*.json")]
            self.assertEqual(len(files), 1)
            self.assertIsNone(json.loads(files[0].read_text())["truncated"])

    def test_short_runs_are_dropped_and_records_hold_no_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            p = write(tmp, [human("secret prompt")] + skill_run("ai-contrib-log", n=2))
            self.assertEqual(runlog.extract(p, out), [])
            p = write(tmp, [human("secret prompt")] + skill_run("ai-contrib-log", n=3), name="t.jsonl")
            rec = json.loads(runlog.extract(p, out)[0].read_text())
            self.assertEqual(set(rec), {"schema", "live", "run_id", "skill", "started", "ended", "truncated", "turns", "tool_calls", "subagent_records", "files_written", "items_touched", "tokens", "interruptions", "budget",
                                        "model", "models", "model_switches", "fallbacks", "first_fallback", "effort", "tokens_by_model", "subagents", "cost_usd_nominal"})
            self.assertEqual((rec["model"], rec["models"], rec["effort"], rec["subagents"], rec["cost_usd_nominal"]), (None, {}, {}, [], None))  # a transcript without the model fields degrades to empty, cost unknown
            self.assertNotIn(SID, json.dumps(rec)); self.assertNotIn("secret", json.dumps(rec))

    def test_summarize_rows_and_baseline_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            self.assertIn("0 run records", runlog.summarize(18, out))
            write(tmp, [human("a")] + skill_run("ai-sprint-radar", n=4))
            runlog.extract(Path(tmp) / "s.jsonl", out)
            s = runlog.summarize(18, out)
            self.assertIn("records\t1\tin_progress\t0", s)
            self.assertRegex(s, r"ai-sprint-radar\t1\t4\t\d")  # 4 tool calls + the final message − 1 = 4 turns (num_turns); eval median from baselines/claude.json
            write(tmp, [human("b")] + skill_run("ai-contrib-log", n=6, stop="tool_use"), name="live.jsonl")  # a run still writing
            runlog.extract(Path(tmp) / "live.jsonl", out)
            s = runlog.summarize(18, out)
            self.assertIn("records\t2\tin_progress\t1", s)
            self.assertNotRegex(s, r"(?m)^ai-contrib-log\t")  # listed as a row, excluded from the per-skill medians
            self.assertRegex(s, r"(?m)\tai-contrib-log\t.*\teof\t-\t-\t0$")

    def test_hook_swallows_errors(self):
        import io
        sys.stdin = io.StringIO('{"transcript_path": "/nonexistent"}')
        self.assertEqual(runlog.hook_main(), 0)
        sys.stdin = io.StringIO("not json")
        self.assertEqual(runlog.hook_main(), 0)
        sys.stdin = sys.__stdin__


class ByItemTests(unittest.TestCase):
    def _rec(self, run_id, skill, files, turns, calls, started, ended, tin=100, tout=10):
        return {"run_id": run_id, "skill": skill, "started": started, "ended": ended, "truncated": None, "turns": turns,
                "tool_calls": {"Bash": calls}, "subagent_records": 0, "files_written": files,
                "tokens": {"input": tin, "output": tout, "cache_read": 5, "cache_write": 1}, "interruptions": 0,
                "budget": {"declared": None, "observed": calls, "breach": False}}

    def test_runs_joined_by_review_dir_and_unattributed_listed(self):
        recs = [
            self._rec("a", "ai-contrib-review", ["contributions/issues/3500007/PLAN.md"], 50, 39, "2026-09-08T17:45:00.000Z", "2026-09-08T19:15:00.000Z"),
            self._rec("b", "ai-contrib-review", ["contributions/issues/3500007/LEDGER.md", "contributions/issues/3500007/scripts/seed.php"], 22, 20, "2026-09-09T03:45:00.000Z", "2026-09-09T04:15:00.000Z"),
            self._rec("c", "ai-contrib-log", ["contributions/2026-sprint-18.md"], 8, 7, "2026-09-09T04:20:00.000Z", "2026-09-09T04:30:00.000Z"),
            self._rec("d", "ai-contrib-review", ["contributions/issues/3500008/GOAL.md"], 4, 3, "2026-09-07T10:00:00.000Z", "2026-09-07T10:10:00.000Z"),
        ]
        s = runlog.by_item(recs)
        self.assertIn("item\truns\tskills\tturns\ttool_calls", s)
        self.assertRegex(s, r"(?m)^3500007\t2\tai-contrib-review\t72\t59\t200\t20\t10\t10\.5\t2026-09-08T17:45\t2026-09-09T04:15\t-\t0\t-\t-\t0\t-\trun$")  # records older than the model fields: no model, no cost
        self.assertRegex(s, r"(?m)^3500008\t1\t")
        self.assertRegex(s, r"(?m)^\(unattributed\)\t1\tai-contrib-log\t8\t7\t")
        self.assertLess(s.index("3500008"), s.index("3500007"))  # ordered by first run
        recs[2]["items_touched"] = {"3500007": 4, "3500008": 1}  # a log run that mostly edited this review dir, read another once
        self.assertRegex(runlog.by_item(recs), r"(?m)^3500007\t3\tai-contrib-log,ai-contrib-review\t80\t66\t")
        self.assertRegex(runlog.by_item(recs), r"(?m)^3500008\t1\t")  # the passing mention did not add a run there
        self.assertEqual(runlog.dominant_items({"items_touched": {"3500007": 2, "3500009": 2}}), ["3500007", "3500009"])  # ties share
        self.assertEqual(runlog.dominant_items({"items_touched": [], "files_written": ["contributions/issues/3500005/x.md"]}), ["3500005"])
        self.assertEqual(runlog.dominant_items({"items_touched": [], "files_written": ["contributions/reviews/3500005/x.md"]}), ["3500005"])

    def test_summarize_by_item_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"; d = out / "2026-sprint-18"; d.mkdir(parents=True)
            (d / "a.json").write_text(json.dumps(self._rec("a", "ai-contrib-review", ["contributions/issues/3500001/PLAN.md"], 3, 3, "2026-09-08T10:00:00.000Z", "2026-09-08T10:30:00.000Z")))
            s = runlog.summarize(18, out, items=True)
            self.assertRegex(s, r"(?m)^3500001\t1\tai-contrib-review\t3\t3\t")
            self.assertIn("0 run records", runlog.summarize(19, out, items=True))


def with_model(recs, model, effort="high", requested=None):
    """Stamp assistant records the way Claude Code does: served model on the message, effort and requested model beside it."""
    for o in recs:
        if o.get("type") == "assistant":
            o["message"]["model"] = model; o["effort"] = effort
            if requested:
                o["requestedModel"] = requested
    return recs


class ModelTests(unittest.TestCase):
    def record(self, recs, tmp, subagents=None):
        p = write(tmp, recs)
        for name, (meta_json, sub_recs) in (subagents or {}).items():
            d = Path(tmp) / "s" / "subagents"; d.mkdir(parents=True, exist_ok=True)
            (d / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in sub_recs))
            (d / (name + ".meta.json")).write_text(json.dumps(meta_json))
        return json.loads(runlog.extract(p, Path(tmp) / "runs")[0].read_text())

    def test_single_model_run_records_model_effort_tokens_and_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            rec = self.record([human("go")] + with_model(skill_run("ai-contrib-review", n=3), "claude-opus-5-5"), tmp)
            self.assertEqual((rec["model"], rec["models"], rec["effort"]), ("claude-opus-5-5", {"claude-opus-5-5": 4}, {"high": 4}))
            self.assertEqual((rec["model_switches"], rec["fallbacks"], rec["first_fallback"]), (0, 0, None))
            self.assertEqual(rec["tokens_by_model"], {"claude-opus-5-5": {"input": 4, "output": 40, "cache_read": 400, "cache_write": 20, "cache_write_1h": 0}})
            self.assertEqual(rec["tokens_by_model"]["claude-opus-5-5"], rec["tokens"])
            # 4 in x $4 + 40 out x $20 + 400 cache read x $0.20 + 20 cache write x $5, per MTok
            self.assertEqual(rec["cost_usd_nominal"], round((4 * 4 + 40 * 20 + 400 * 0.20 + 20 * 5) / 1e6, 2))

    def test_one_reply_split_over_content_block_records_counts_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = skill_run("ai-contrib-review", n=3)
            dup = json.loads(json.dumps(run[1])); dup["uuid"] = "dup"  # a second record of the same message id
            rec = self.record([human("go")] + with_model(run[:2] + [dup] + run[2:], "claude-fable-5-2", "medium"), tmp)
            self.assertEqual((rec["models"], rec["effort"]), ({"claude-fable-5-2": 4}, {"medium": 4}))

    def test_model_change_and_mixed_effort_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = with_model(skill_run("ai-contrib-review", n=3, stop="tool_use"), "claude-fable-5-2", "medium")
            b = with_model(skill_run("ai-contrib-review", n=2, req_prefix="q", start=5, invoke=False), "claude-opus-5-5")
            rec = self.record([human("go")] + a + b, tmp)
            self.assertEqual((rec["model"], rec["model_switches"]), ("claude-fable-5-2", 1))
            self.assertEqual(rec["models"], {"claude-fable-5-2": 4, "claude-opus-5-5": 3})
            self.assertEqual(rec["effort"], {"medium": 4, "high": 3})
            self.assertEqual(runlog.effort_label(rec), "medium+high")
            self.assertEqual(len(runlog.drift(rec)), 2)  # the model change and the effort below high
            self.assertEqual(runlog.drift(dict(rec, skill="ai-contrib-log")), [])  # only review and build runs warn

    def test_requested_model_mismatch_is_a_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = with_model(skill_run("ai-contrib-review", n=3), "claude-fable-5-2", requested="claude-fable-5-2")
            run[3]["message"]["model"] = "claude-opus-4-8"  # second tool call served by the fallback model
            rec = self.record([human("go")] + run, tmp)
            self.assertEqual(rec["fallbacks"], 1)
            self.assertEqual((rec["first_fallback"]["requested"], rec["first_fallback"]["served"]), ("claude-fable-5-2", "claude-opus-4-8"))
            self.assertIsNone(rec["cost_usd_nominal"])  # no price for claude-opus-4-8: unknown, not zero
            self.assertIn("served by claude-opus-4-8 instead of claude-fable-5-2", runlog.drift(rec)[0])

    def test_subagents_attach_by_spawning_tool_use_then_by_time_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = with_model(skill_run("ai-contrib-review", n=3), "claude-fable-5-2")
            spawn_id = run[1]["message"]["content"][0]["id"]
            sub = lambda i: with_model([tool("Read", req="s%d" % i, i=i, sidechain=True), asst([{"type": "text", "text": "x"}], "s%de" % i, i=i, sidechain=True)], "claude-opus-5-5")
            rec = self.record([human("go")] + run, tmp, {
                "agent-a1": ({"agentType": "general-purpose", "toolUseId": spawn_id, "model": "opus"}, sub(50)),   # spawned by this run, outside its window
                "agent-a2": ({"agentType": "Explore", "toolUseId": "toolu_nested"}, sub(2)),                         # spawned by a subagent, inside the window
                "agent-a3": ({"agentType": "general-purpose", "toolUseId": "toolu_other"}, sub(40)),                 # another run's subagent
            })
            self.assertEqual([(a["agent_type"], a["model"], a["replies"]) for a in rec["subagents"]], [("general-purpose", "claude-opus-5-5", 2), ("Explore", "claude-opus-5-5", 2)])
            self.assertEqual(rec["subagents"][0]["tokens"], {"input": 2, "output": 20, "cache_read": 200, "cache_write": 10, "cache_write_1h": 0})
            self.assertNotIn("tool_use_id", rec["subagents"][0])
            self.assertEqual(rec["subagent_records"], 0)  # the old in-transcript count stays as it was

    def test_queued_attachment_does_not_stretch_the_subagent_span(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = with_model(skill_run("ai-contrib-review", n=3), "claude-fable-5-2")
            sub = with_model([tool("Read", req="s1", i=20, sidechain=True)], "claude-opus-5-5")
            queued = {"type": "attachment", "attachment": {"type": "queued_command"}, "timestamp": run[0]["timestamp"]}
            rec = self.record([human("go")] + run, tmp, {
                "agent-a1": ({"agentType": "general-purpose", "toolUseId": run[1]["message"]["content"][0]["id"]}, [queued] + sub)})
            self.assertEqual((rec["subagents"][0]["started"], rec["subagents"][0]["ended"]), (sub[0]["timestamp"], sub[0]["timestamp"]))

    def test_item_records_follow_the_review_dir_without_a_skill_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            rd = lambda iid, req, i: tool("Read", {"file_path": "/x/contributions/issues/%s/LEDGER.md" % iid}, req=req, i=i)
            spawn = tool("Agent", {"prompt": "audit"}, req="a3", i=3)
            recs = [human("review 3500111")] + with_model([rd("3500111", "a1", 1), tool("Bash", req="a2", i=2), spawn], "claude-fable-5-2", "medium") \
                + with_model([tool("Bash", req="x1", skill="ai-sprint-radar", i=4)], "claude-fable-5-2", "medium") \
                + with_model([tool("Bash", req="x2", i=5)], "claude-fable-5-2", "medium") \
                + with_model([rd("3500222", "b1", 6), tool("Bash", req="b2", i=7)], "claude-opus-5-5")
            sub_recs = with_model([tool("Read", req="s1", i=3, sidechain=True)], "claude-opus-5-5")
            p = write(tmp, recs)
            d = Path(tmp) / "s" / "subagents"; d.mkdir(parents=True)
            (d / "agent-a1.jsonl").write_text(json.dumps(sub_recs[0]) + "\n")
            (d / "agent-a1.meta.json").write_text(json.dumps({"agentType": "general-purpose", "toolUseId": spawn["message"]["content"][0]["id"]}))
            out = Path(tmp) / "runs"
            self.assertEqual([json.loads(f.read_text())["skill"] for f in runlog.extract(p, out)], ["ai-sprint-radar"])  # no review skill run in this session
            recs_out = {r["item"]: r for r in (json.loads(f.read_text()) for f in out.rglob("items/*.json"))}
            self.assertEqual(sorted(recs_out), ["3500111", "3500222"])
            self.assertEqual((recs_out["3500111"]["models"], recs_out["3500111"]["effort"]), ({"claude-fable-5-2": 3}, {"medium": 3}))  # the radar reply and the one after it are left out
            self.assertEqual([a["model"] for a in recs_out["3500111"]["subagents"]], ["claude-opus-5-5"])
            self.assertEqual((recs_out["3500222"]["model"], recs_out["3500222"]["subagents"]), ("claude-opus-5-5", []))
            self.assertNotIn(SID, json.dumps(recs_out))
            s = runlog.drivers(18, out)
            self.assertRegex(s, r"(?m)^3500111\tclaude-fable-5-2\tclaude-fable-5-2 x3\tmedium\t1\t30\t300\tclaude-opus-5-5 x1\t0\t")
            self.assertRegex(s, r"(?m)^3500222\tclaude-opus-5-5\t")
            self.assertIn("0 item records", runlog.drivers(19, out))
            self.assertIn("records\t1\t", runlog.summarize(18, out))  # item records never enter the run summaries

    def test_by_model_table_and_summary_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            write(tmp, [human("a")] + with_model(skill_run("ai-contrib-review", n=4), "claude-fable-5-2", "medium"), name="a.jsonl")
            write(tmp, [human("b")] + with_model(skill_run("ai-contrib-review", n=6), "claude-opus-5-5"), name="b.jsonl")
            for n in ("a.jsonl", "b.jsonl"):
                runlog.extract(Path(tmp) / n, out)
            s = runlog.summarize(18, out, models=True)
            self.assertRegex(s, r"(?m)^ai-contrib-review\tclaude-fable-5-2\tmedium\t1\t4\t50\t500\t0\t0\t0\t0\.00$")
            self.assertRegex(s, r"(?m)^ai-contrib-review\tclaude-opus-5-5\thigh\t1\t6\t")
            self.assertRegex(runlog.summarize(18, out), r"(?m)\tclaude-fable-5-2\tmedium\t0$")
            self.assertRegex(runlog.summarize(18, out, items=False), r"model\teffort\tfallbacks")

    def test_hook_warns_once_per_run_and_reason(self):
        import io
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "runs"
            p = write(tmp, [human("go")] + with_model(skill_run("ai-contrib-review", n=3), "claude-fable-5-2", "medium"))
            def fire():
                sys.stdin, sys.stdout, buf = io.StringIO(json.dumps({"transcript_path": str(p)})), io.StringIO(), None
                try:
                    runlog.hook_main(out); buf = sys.stdout.getvalue()
                finally:
                    sys.stdin, sys.stdout = sys.__stdin__, sys.__stdout__
                return buf
            first = fire()
            self.assertIn("effort medium, not high", json.loads(first)["systemMessage"])
            self.assertEqual(fire(), "")  # the same run and reason does not warn on the next Stop
            quiet = write(tmp, [human("go")] + with_model(skill_run("ai-contrib-review", n=3, req_prefix="q"), "claude-fable-5-2"), name="q.jsonl")
            p = quiet
            self.assertEqual(fire(), "")  # high effort, one model: nothing to say


def spend(recs, at, write=5, read=100, hour=False):
    """Give each reply a timestamp, a message id and cache usage."""
    for o in recs:
        o["timestamp"] = at
        if o["type"] == "assistant":
            o["message"]["usage"].update(cache_creation_input_tokens=write, cache_read_input_tokens=read,
                                         cache_creation={"ephemeral_1h_input_tokens": write if hour else 0, "ephemeral_5m_input_tokens": 0 if hour else write})
    return recs


class TelemetryTests(unittest.TestCase):
    A, B = "3500111", "3500222"
    OTHER = "99999999-2222-3333-4444-555555555555"

    def doc(self, iid, req, skill=None):
        return tool("Read", {"file_path": "/x/contributions/issues/%s/LEDGER.md" % iid}, req=req, skill=skill)

    def items(self, tmp, recs, name="s.jsonl"):
        runlog.extract(write(tmp, recs, name), Path(tmp) / "runs")
        return {r["item"]: r for r in (json.loads(f.read_text()) for f in (Path(tmp) / "runs").rglob("items/*.json"))}

    def test_item_budget_covers_work_after_the_next_user_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            recs = [human("review"), load("ai-contrib-review")] + [self.doc(self.A, "a%d" % i, "ai-contrib-review") for i in range(3)] + [text("a9", "ai-contrib-review")]
            recs += [human("go on")] + [tool("Bash", req="b%d" % i) for i in range(5)] + [human("<task-notification>done"), tool("Bash", req="c1")]
            recs += [human("[Request interrupted by user]"), human("now the other one"), self.doc(self.B, "d1")]
            got = self.items(tmp, with_model(recs, "claude-opus-5-6"))
            self.assertEqual((sum(got[self.A]["tool_calls"].values()), got[self.A]["prompts"], got[self.A]["interruptions"]), (9, 2, 1))
            self.assertEqual((got[self.A]["skills"], got[self.B]["prompts"], got[self.B]["interruptions"]), (["ai-contrib-review"], 1, 0))
            run = runlog.load_records(18, Path(tmp) / "runs")[1]
            self.assertEqual([sum(r["tool_calls"].values()) for r in run], [3])
            table = runlog.summarize(18, Path(tmp) / "runs", items=True)
            self.assertRegex(table, r"(?m)^%s\t1\tai-contrib-review\t\d+\t9\t.*\t2\t1\t0\titem$" % self.A)  # the skill run is not added again
            log = {"run_id": "l", "skill": "ai-contrib-log", "started": "2026-09-08T12:00:00Z", "turns": 2, "tool_calls": {"Bash": 2}, "items_touched": {self.A: 1}, "interruptions": 0}
            table = runlog.by_item([log], runlog.load_items(18, Path(tmp) / "runs"))
            self.assertRegex(table, r"(?m)^%s\t2\tai-contrib-log,ai-contrib-review\t\d+\t11\t.*\t2\t1\t0\titem$" % self.A)

    def test_interrupt_marker_after_a_run_counts_once(self):
        recs = [human("a")] + skill_run("ai-contrib-review", stop="tool_use") + [human("[Request interrupted by user for tool use]"), human("stop")]
        self.assertEqual([r["interruptions"] for r in runlog.runs(recs)], [1])
        recs = [human("a")] + skill_run("ai-contrib-review") + [human("thanks")]
        self.assertEqual([r["interruptions"] for r in runlog.runs(recs)], [0])

    def test_item_without_tool_counts_falls_back_to_its_runs(self):
        run = {"run_id": "a", "skill": "ai-contrib-review", "started": "2026-09-08T10:00:00Z", "ended": "2026-09-08T11:00:00Z", "turns": 3,
               "tool_calls": {"Bash": 3}, "items_touched": {self.A: 2}, "tokens": {}}
        old = {"item": self.A, "models": {}, "subagents": [], "started": "2026-09-08T10:00:00Z", "cost_usd_nominal": 9}
        self.assertRegex(runlog.by_item([run], [old]), r"(?m)^%s\t1\tai-contrib-review\t3\t3\t.*\trun$" % self.A)

    def test_cache_writes_are_priced_by_ttl(self):
        t = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 1_000_000}
        self.assertEqual(runlog.nominal_cost({"claude-opus-5-6": t}), 5.0)
        self.assertEqual(runlog.nominal_cost({"claude-opus-5-6": dict(t, cache_write_1h=1_000_000)}), 8.0)
        self.assertEqual(runlog.nominal_cost({"claude-sonnet-5-6": dict(t, cache_write_1h=400_000)}), 3.1)
        with tempfile.TemporaryDirectory() as tmp:
            recs = spend(with_model([self.doc(self.A, "a1")], "claude-opus-5-6"), _ts(1), write=70, hour=True)
            tokens = self.items(tmp, recs)[self.A]["tokens"]
            self.assertEqual((tokens["cache_write"], tokens["cache_write_1h"]), (70, 70))

    def test_resume_rewrite_needs_a_long_pause_and_a_mostly_rewritten_context(self):
        big, m = 200_000, "claude-opus-5-6"
        def one(req, at, **k):
            return spend(with_model([self.doc(self.A, req)], m), "2026-09-08T%s:00.000Z" % at, **k)
        recs = one("a1", "10:00", write=big) + one("a2", "10:50", write=big) + one("a3", "12:00", write=big) + one("a4", "14:00", write=9, read=big) + one("a5", "16:00", write=9, read=0)
        dup = json.loads(json.dumps(recs[2])); dup["uuid"] = "dup"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.items(tmp, recs[:3] + [dup] + recs[3:])[self.A]["resume_rewrites"], {"count": 1, "tokens": big})

    def fork(self):
        shared = with_model([human("a"), load("ai-contrib-review")] + [self.doc(self.A, "a%d" % i, "ai-contrib-review") for i in range(3)] + [text("a9", "ai-contrib-review")], "claude-opus-5-6")
        mine = lambda n, req: with_model([tool("Bash", req=req + str(i), skill="ai-contrib-review") for i in range(n)], "claude-opus-5-6")
        return shared, mine(1, "o"), [dict(o, sessionId=self.OTHER) for o in mine(4, "f")]

    def test_fork_history_counts_once_and_the_branch_is_kept(self):
        shared, orig, branch = self.fork()
        for order in ((SID, self.OTHER), (self.OTHER, SID)):
            with tempfile.TemporaryDirectory() as tmp:
                body = {SID: shared + orig, self.OTHER: shared + branch}
                paths = {sid: write(tmp, recs, sid + ".jsonl") for sid, recs in body.items()}
                for sid in order:
                    runlog.extract(paths[sid], Path(tmp) / "runs")
                recs = [json.loads(f.read_text()) for f in (Path(tmp) / "runs").rglob("items/*.json")]
                self.assertEqual(sorted(sum(r["tool_calls"].values()) for r in recs), [4, 4])  # 3 shared + 1, and 4 on the branch
                self.assertEqual(sorted(sum(r["tool_calls"].values()) for r in runlog.load_records(18, Path(tmp) / "runs")[1]), [4, 4])

    def test_fork_keeps_its_history_when_the_original_is_gone(self):
        shared, _, branch = self.fork()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sum(self.items(tmp, shared + branch, self.OTHER + ".jsonl")[self.A]["tool_calls"].values()), 7)

    def test_a_newer_schema_replaces_a_record_that_ended_later(self):
        old = {"ended": "2026-09-08T12:00:00Z", "truncated": None}
        self.assertFalse(runlog.stale(old, {"schema": 2, "ended": "2026-09-08T11:00:00Z"}))
        self.assertTrue(runlog.stale(dict(old, schema=2), {"schema": 2, "ended": "2026-09-08T11:00:00Z"}))

    def evals(self, req, n=1):
        return [tool("Bash", {"command": "python3 evals/run.py --static"}, req="%s%d" % (req, i)) for i in range(n)]

    def test_toolkit_turns_are_not_charged_to_the_last_item(self):
        plain = lambda req, n: [tool("Bash", req="%s%d" % (req, i)) for i in range(n)]
        recs = [human("review"), self.doc(self.A, "a1")] + plain("a", 2)
        recs += [human("go on")] + plain("b", 4)                                          # still the review
        recs += [human("build the replay set"), self.doc(self.A, "c1")] + plain("c", 5) + self.evals("ce")  # reads the item as an example
        recs += [human("open the PR")] + plain("d", 3)                                    # names nothing after toolkit work
        with tempfile.TemporaryDirectory() as tmp:
            got = self.items(tmp, with_model(recs, "claude-opus-5-6"))
            self.assertEqual((sorted(got), sum(got[self.A]["tool_calls"].values()), got[self.A]["prompts"]), ([self.A], 7, 2))
        back = recs + [human("back to the review"), self.doc(self.A, "e1")] + plain("e", 1)
        with tempfile.TemporaryDirectory() as tmp:
            got = self.items(tmp, with_model(back, "claude-opus-5-6"))
            self.assertEqual((sum(got[self.A]["tool_calls"].values()), got[self.A]["prompts"]), (9, 3))

    def test_a_subagent_of_a_toolkit_turn_is_not_charged(self):
        spawn = tool("Agent", {"prompt": "review the toolkit PR"}, req="b1", i=5)
        recs = with_model([human("review"), self.doc(self.A, "a1"), human("toolkit")] + self.evals("e") + [spawn], "claude-opus-5-6")
        for i, o in enumerate(recs):
            o["timestamp"] = _ts(i)
        nested = dict(tool("Read", req="s2", sidechain=True), timestamp=_ts(9))
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "s" / "subagents"; d.mkdir(parents=True)
            for name, use in (("a1", spawn["message"]["content"][0]["id"]), ("a2", "toolu_nested")):
                (d / ("agent-%s.jsonl" % name)).write_text(json.dumps(with_model([nested], "claude-fable-5-2")[0]) + "\n")
                (d / ("agent-%s.meta.json" % name)).write_text(json.dumps({"agentType": "general-purpose", "toolUseId": use}))
            self.assertEqual(self.items(tmp, recs)[self.A]["subagents"], [])

    def test_an_eval_call_or_two_in_a_long_review_turn_keeps_the_turn(self):
        recs = [human("review"), self.doc(self.A, "a1")] + [tool("Bash", req="b%d" % i) for i in range(20)] + self.evals("e", 2)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sum(self.items(tmp, with_model(recs, "claude-opus-5-6"))[self.A]["tool_calls"].values()), 23)

    def test_a_later_scan_removes_or_shrinks_what_it_no_longer_charges(self):
        first = [human("review"), self.doc(self.A, "a1"), human("replay"), self.doc(self.A, "b1"), self.doc(self.B, "b2")]
        with tempfile.TemporaryDirectory() as tmp:
            before = self.items(tmp, with_model(first, "claude-opus-5-6"))
            self.assertEqual((sorted(before), sum(before[self.A]["tool_calls"].values())), ([self.A, self.B], 2))
            items = next((Path(tmp) / "runs").glob("*/items"))
            other = items / ("%s-%s.json" % (self.B, "0" * 12)); other.write_text(json.dumps(before[self.B]))  # another session's record
            grown = first + self.evals("e", 2)
            for i, o in enumerate(grown):
                o["timestamp"] = _ts(i)
            self.items(tmp, with_model(grown, "claude-opus-5-6"))
            left = {f.name: json.loads(f.read_text()) for f in items.glob("*.json")}
            self.assertEqual(len(left), 2)
            self.assertIn(other.name, left)
            self.assertEqual([sum(r["tool_calls"].values()) for n, r in left.items() if n.startswith(self.A)], [1])
            self.items(tmp, with_model(first, "claude-opus-5-6"))  # an older snapshot of the transcript does not bring them back
            self.assertEqual(len(list(items.glob("*.json"))), 2)

    def test_eval_fixture_ids_are_not_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.items(tmp, with_model([self.doc("1000002", "a1")], "claude-opus-5-6")), {})

    def test_toolkit_development_is_kept_out_of_the_summaries(self):
        self.assertTrue(runlog.is_live("ai-contrib-build", {self.A: 1}, 2, 25))
        self.assertTrue(runlog.is_live("ai-contrib-build", {self.A: 1, "9300301": 5}))
        self.assertFalse(runlog.is_live("ai-contrib-build", {"9300301": 2}))
        self.assertFalse(runlog.is_live("ai-contrib-review", {self.A: 1}, 41, 88))
        self.assertFalse(runlog.is_live("ai-sprint-radar", {}, 1, 30))
        self.assertTrue(runlog.is_live("ai-sprint-retro", {}, 3, 5))
        for path, hit in (("python3 evals/run.py --static", True), ("/x/drupal-ai-toolkit/evals/cases/a", True), ("web/modules/contrib/ai/evals/run.php", False)):
            self.assertEqual(bool(runlog.EVALS_RE.search(json.dumps({"command": path}))), hit, path)
        with tempfile.TemporaryDirectory() as tmp:
            recs = [human("a"), load("ai-contrib-build")] + [tool("Bash", {"command": "python3 evals/run.py"}, req="r%d" % i, skill="ai-contrib-build") for i in range(3)]
            out = Path(tmp) / "runs"
            self.assertEqual(self.items(tmp, with_model(recs + [self.doc("9300301", "x")], "claude-opus-5-6")), {})
            self.assertFalse(runlog.load_records(18, out)[1][0]["live"])
            self.assertIn("1 not live", runlog.summarize(18, out))
            runlog.extract(write(tmp, [human("b")] + skill_run("ai-contrib-log", req_prefix="q"), "t.jsonl"), out)
            self.assertIn("records\t1\tin_progress\t0\tcompaction_truncated\t0\tnot_live\t1\t", runlog.summarize(18, out))


class RoundTests(unittest.TestCase):
    A = "3500111"
    DIR = "/x/contributions/issues/3500111/"

    def sh(self, req, command, skill=None):
        return tool("Bash", {"command": command}, req=req, skill=skill)

    def session(self, tmp, recs, day="2026-09-08", name="s.jsonl"):
        """Give the records rising times on one day and extract them."""
        for i, o in enumerate(recs):
            o["timestamp"] = "%sT10:%02d:00.000Z" % (day, i)
        runlog.extract(write(tmp, with_model(recs, "claude-opus-5-6"), name), Path(tmp) / "runs")

    def findings(self, tmp, *posted):
        d = Path(tmp) / "issues" / self.A; d.mkdir(parents=True)
        (d / "findings.json").write_text(json.dumps({"rounds": [{"round": n, "posted": day} for n, day in enumerate(posted, 1)]}))

    def table(self, tmp, sprint=18):
        lines = runlog.by_round(sprint, Path(tmp) / "runs", Path(tmp) / "issues").splitlines()
        rows = [dict(zip(lines[0].split("\t"), l.split("\t"))) for l in lines[1:] if l.startswith("35")]
        return [(r["round"], r["kind"], r["posted"], int(r["tool_calls"])) for r in rows], lines

    def test_rounds_split_at_the_posted_text(self):
        saves = {"cp": "cp /tmp/n.md %sposted-1.md", "redirect": "I=%s; jq -r .body n | tr -d x > $I/posted-$id.md",
                 "python": "python3 - <<'PY'\nopen('%sposted-1.md','w').write(b)\nPY"}
        for form, save in saves.items():
            with tempfile.TemporaryDirectory() as tmp:
                self.session(tmp, [human("review"), self.sh("a1", "cat %sPLAN.md" % self.DIR), self.sh("a2", "ls"),
                                   human("posted, log it"), self.sh("b1", save % self.DIR, "ai-contrib-log"),
                                   human("why this severity?"), self.sh("c1", "cat %sLEDGER.md" % self.DIR),
                                   human("they pushed, look again"), self.sh("d1", "cat %sposted-1.md; echo x > %sLEDGER-round2.md" % (self.DIR, self.DIR)), self.sh("d2", "ls"),
                                   human("posted"), self.sh("e1", "cp n.md %sposted-2.md" % self.DIR), self.sh("e2", "git commit"),
                                   human("thanks"), self.sh("f1", "ls")])
                # the question between the rounds belongs to the segment that ends with the round 2 post
                self.assertEqual(self.table(tmp)[0], [("1", "first", "yes", 2), ("2", "re-review", "yes", 5), ("2", "after", "-", 1)], form)

    def test_reading_a_posted_text_does_not_end_the_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.session(tmp, [human("a"), self.sh("a1", "cat %sposted-1.md | head -5; grep -n x %sLEDGER-round2.md > /tmp/x" % (self.DIR, self.DIR)), human("b"), self.sh("b1", "ls")])
            self.assertEqual(self.table(tmp)[0], [("1", "first", "no", 2)])

    def test_a_second_comment_of_the_same_round_is_not_a_new_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.session(tmp, [human("a"), self.sh("a1", "cp n %sposted-1.md" % self.DIR), human("b"), self.sh("b1", "cp n %sposted-2.md" % self.DIR)])
            self.assertEqual(self.table(tmp)[0], [("1", "first", "yes", 1), ("1", "after", "-", 1)])

    def test_findings_number_a_round_whose_predecessor_ran_elsewhere(self):
        post = [human("a"), self.sh("a1", "cat %sPLAN.md" % self.DIR), human("b"), self.sh("b1", "cp n %sposted-3.md" % self.DIR)]
        with tempfile.TemporaryDirectory() as tmp:
            self.findings(tmp, "2026-09-07", "2026-09-08")
            self.session(tmp, post)
            self.assertEqual(self.table(tmp)[0], [("2", "re-review", "yes", 2)])
        with tempfile.TemporaryDirectory() as tmp:  # work on a later day, no sign of a new round
            self.findings(tmp, "2026-09-07")
            self.session(tmp, post[:2])
            self.assertEqual(self.table(tmp)[0], [("1", "after", "-", 1)])

    def test_a_round_over_two_sessions_is_one_row_and_sprints_stay_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.session(tmp, [human("a"), self.sh("a1", "cat %sPLAN.md" % self.DIR)])
            self.session(tmp, [dict(o, sessionId="other") for o in [human("b"), self.sh("b1", "cp n %sposted-1.md" % self.DIR)]], "2026-09-09", "t.jsonl")
            self.session(tmp, [dict(o, sessionId="third") for o in [human("c"), self.sh("c1", "echo > %sLEDGER-round2.md" % self.DIR)]], "2026-09-22", "u.jsonl")
            self.assertEqual(self.table(tmp)[0], [("1", "first", "yes", 2)])
            self.assertEqual(self.table(tmp, 19)[0], [("2", "re-review", "no", 1)])  # numbered from the sprint before

    def test_costs_and_subagents_follow_their_round(self):
        spawn = tool("Agent", {"prompt": "audit"}, req="b1")
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "s" / "subagents"; d.mkdir(parents=True)
            sub = spend(with_model([tool("Read", req="s1", sidechain=True)], "claude-fable-5-2"), "2026-09-08T10:30:00.000Z", write=1_000_000)
            (d / "agent-a1.jsonl").write_text(json.dumps(sub[0]) + "\n")
            (d / "agent-a1.meta.json").write_text(json.dumps({"agentType": "general-purpose", "toolUseId": spawn["message"]["content"][0]["id"]}))
            recs = [human("a"), self.sh("a1", "cp n %sposted-1.md" % self.DIR), human("b"), spawn, self.sh("b2", "echo > %sLEDGER-round2.md" % self.DIR)]
            spend(recs, "", write=1_000_000)
            self.session(tmp, recs)
            rows, lines = self.table(tmp)
            got = [dict(zip(lines[0].split("\t"), l.split("\t"))) for l in lines[1:3]]
            self.assertEqual([(r["agents"], r["agents_usd"], r["cost_usd"]) for r in got], [("0", "0.00", "5.00"), ("1", "10.00", "20.00")])
            item = json.loads(next((Path(tmp) / "runs").glob("*/items/*.json")).read_text())
            self.assertAlmostEqual(sum(r["cost_usd"] for r in item["rounds"]), item["cost_usd_nominal"], 2)
            self.assertIn("first\t1\t5.00\t5.00\t20%", lines)
            self.assertIn("not posted\t1\t20.00\t20.00\t80%", lines)  # an open or dropped round stays out of the medians

    def test_the_source_of_a_copy_is_not_written(self):
        w = lambda c, name=runlog.ROUND_FILE: bool(runlog.written({"name": "Bash", "input": {"command": c}}, name))
        for command, hit in (("cp a/review-draft-round2.md a/posted-9.md", False), ("cp /tmp/x a/LEDGER-round2.md\nls", True), ("cp x 'a/LEDGER-round2.md' && ls", True),
                             ("cat a/LEDGER-round2.md > /tmp/x", False), ("tr -d x < n > $I/LEDGER-round2.md", True), ("open(I+'LEDGER-round2.md','a').write(x)", True),
                             ("open(I+'LEDGER-round2.md').read()", False), ("git add a/LEDGER-round2.md", False),
                             ("cat > a/LEDGER-round2.md <<'EOF'\nx\nEOF", True), ("tee a/LEDGER-round2.md <<EOF", True)):
            self.assertEqual(w(command), hit, command)
        self.assertTrue(runlog.written({"name": "Write", "input": {"file_path": "/x/posted-1.md"}}, runlog.POSTED))
        self.assertFalse(runlog.written({"name": "Read", "input": {"file_path": "/x/posted-1.md"}}, runlog.POSTED))

    def test_a_save_closes_the_item_whose_folder_it_uses(self):
        other = "/x/contributions/issues/3500222"
        with tempfile.TemporaryDirectory() as tmp:  # reads another item first, then saves through a variable
            self.session(tmp, [human("a"), self.sh("a1", "cat %sPLAN.md" % self.DIR), human("posted"),
                               self.sh("b1", "tail %s/LEDGER.md; I=%s\ncp n $I/posted-1.md" % (other, self.DIR.rstrip("/"))), human("b"), self.sh("c1", "cat %sPLAN.md" % self.DIR)])
            self.assertEqual(self.table(tmp)[0], [("1", "first", "yes", 2), ("1", "after", "-", 1)])
        with tempfile.TemporaryDirectory() as tmp:  # saves item A while B is the item worked
            self.session(tmp, [human("a"), self.sh("a1", "cat %sPLAN.md" % self.DIR), human("b"), self.sh("b1", "cat %s/PLAN.md" % other),
                               human("A is posted"), self.sh("c1", "cp %sreview-draft-round2.md %sposted-1.md" % (self.DIR, self.DIR), "ai-contrib-log")])
            self.assertEqual(self.table(tmp)[0], [("1", "first", "yes", 1), ("1", "first", "no", 1)])

    def test_an_item_folder_without_a_trailing_slash_names_the_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.session(tmp, [human("a"), self.sh("a1", "I=%s; ls $I" % self.DIR.rstrip("/")), self.sh("a2", "ls")])
            self.assertEqual(self.table(tmp)[0], [("1", "first", "no", 2)])

    def test_running_the_toolkit_tests_is_toolkit_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.session(tmp, [human("a"), self.sh("a1", "cat %sPLAN.md" % self.DIR), self.sh("a2", "python3 scripts/contrib/test_runlog.py")])
            self.assertIn("0 review rounds", self.table(tmp)[1][0])

    def test_nothing_to_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("0 review rounds", runlog.by_round(18, Path(tmp) / "runs", Path(tmp)))


if __name__ == "__main__":
    unittest.main()
