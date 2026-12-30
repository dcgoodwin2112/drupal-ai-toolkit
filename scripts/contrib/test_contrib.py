#!/usr/bin/env python3
"""Offline tests for contrib.py parsing and rewriting. Run: python3 scripts/contrib/test_contrib.py"""
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contrib  # noqa: E402

LEDGER = """# 2026Sprint17 — 2026-08-24 → 2026-09-06

<!-- generated:weekly refreshed=2026-09-01 -->
| Week of | Items | Posts | Pushes | Hours |
|---|---|---|---|---|
<!-- /generated -->

## Items

### [ai_context #1](https://x/1) — First
<!-- generated:facts refreshed=2026-09-01 -->
- outcome: active
- mr: !10 opened → 1.0.x
<!-- /generated -->
- role: review, push-fix
- domains: `a.b`, `c.d`

#### Activity
- 2026-08-30 · ~3h · Review. Notes 11, 12. Push `1-branch` ×2. Opened !10.
- 2026-08-31 · ?h · More. Note 13 and 14. Push `other-ref` x3. Both push gates and the opened form don't count.
- learned: something

### [ai #2](https://x/2) — Second
<!-- generated:facts --><!-- /generated -->
- role: author-issue
- domains: `c.d`

#### Activity
- 2026-09-01 · 1.5h · Filed. Opened #2. Mentions !99 in prose.

### Environment & sprint tooling
- role: tooling
- domains: `t.x`

#### Activity
- 2026-08-25 · ~2h · Setup.

## Sprint notes
"""


class ParseTests(unittest.TestCase):
    def setUp(self):
        self.items = contrib.parse_lines(LEDGER.split("\n"))

    def test_items_and_headings(self):
        self.assertEqual([(i["proj"], i["iid"]) for i in self.items], [("ai_context", 1), ("ai", 2), (None, None)])
        self.assertEqual(self.items[2]["title"], "Environment & sprint tooling")

    def test_activity_grammar(self):
        a = self.items[0]["activity"]
        self.assertEqual((a[0]["hours"], a[0]["est"], a[0]["notes"], a[0]["pushes"], a[0]["opened"]), (3.0, True, [11, 12], 2, ["!10"]))
        self.assertEqual((a[1]["hours"], a[1]["notes"], a[1]["pushes"], a[1]["opened"]), (None, [13, 14], 3, []))
        self.assertEqual(self.items[1]["activity"][0]["opened"], ["#2"])  # bare !99 in prose is not an Opened ref
        self.assertIsNone(contrib.ACT_RE.match("- 2026-09-01 · 1.2.3h · bad"))

    def test_inline_facts_marker(self):
        self.assertEqual(self.items[1]["facts"], [23, 23])  # same line open/close

    def test_weekly(self):
        rows = contrib.weekly_block(self.items)
        self.assertEqual(rows[0], "| Week of | Items | Posts | Pushes | Sprint h | Off-sprint h | Other h |")
        self.assertIn("| 2026-08-24 | 2 | 3 | 2 | ~5 | — | — |", rows)  # no track: line → sprint
        self.assertIn("| 2026-08-31 | 2 | 3 | 3 | 1.5 (+1 unfilled) | — | — |", rows)
        self.assertEqual(rows[-1], "| **Total** | **3** | **6** | **5** | **~6.5 (+1 unfilled)** | **—** | **—** |")

    def test_week_of_sunday(self):
        self.assertEqual(contrib.week_of("2026-08-30"), "2026-08-24")


TRACK_LEDGER = """# 2026Sprint19 — 2026-09-21 → 2026-10-04

## Items

### [ai_context #1](https://x/1) — Labelled
<!-- generated:facts refreshed=2026-09-22 -->
- labels: 2026Sprint18 · ai::inside
<!-- /generated -->
- role: review
- track: sprint

#### Activity
- 2026-09-21 · 2h · Review. Note 1.

### [tool #2](https://x/2) — Off-sprint
<!-- generated:facts refreshed=2026-09-22 -->
- labels: —
<!-- /generated -->
- role: review
- track: initiative

#### Activity
- 2026-09-22 · 2.5h · Review. Note 2.
- 2026-09-29 · ?h · Round 2. Note 3.

### [sample_mcp_server #3](https://x/3) — Own module
<!-- generated:facts refreshed=2026-09-22 -->
- labels: —
<!-- /generated -->
- role: author-mr
- track: other

#### Activity
- 2026-09-22 · ~1h · Bump. Opened !27.

### [ai #4](https://x/4) — Wrong track
<!-- generated:facts refreshed=2026-09-22 -->
- labels: 2026Sprint20
<!-- /generated -->
- role: review
- track: sprint

#### Activity
- 2026-09-23 · 1h · Early look. Note 4.

### [ai #5](https://x/5) — Retagged
<!-- generated:facts refreshed=2026-09-22 -->
- labels: 2026Sprint19
<!-- /generated -->
- role: review
- track: initiative

#### Activity
- 2026-09-23 · 0.5h · Look. Note 5.

### [ai #6](https://x/6) — Typo
<!-- generated:facts --><!-- /generated -->
- track: sprnt

## Sprint notes
"""


class SprintWindowTests(unittest.TestCase):
    def test_headerless_ledger_counts_from_previous_header(self):
        import datetime as dt, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "2026-sprint-19.md").write_text("# 2026Sprint19 — 2026-09-21 → 2026-10-18\n")
            (d / "2026-sprint-22.md").write_text("no header yet\n")
            self.assertEqual(contrib.sprint_window(d / "2026-sprint-22.md"), (22, dt.date(2026, 11, 16), dt.date(2026, 11, 29)))

    def test_headerless_ledger_counts_across_the_year(self):
        import datetime as dt, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "2026-sprint-24.md").write_text("# 2026Sprint24 — 2026-12-14 → 2027-01-10\n")
            (d / "2027-sprint-26.md").write_text("no header yet\n")
            self.assertEqual(contrib.sprint_window(d / "2027-sprint-26.md"), (26, dt.date(2027, 1, 25), dt.date(2027, 2, 7)))


class SprintLabelTests(unittest.TestCase):
    """Sprint numbers run on across years: 2026Sprint24 is followed by 2027Sprint25."""

    def _labels(self, headers, *numbers):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            for name, header in headers.items():
                (Path(tmp) / name).write_text(header + "\n")
            with patch.object(contrib, "CONTRIB", Path(tmp)):
                return [contrib.sprint_label(n) for n in numbers]

    def test_year_follows_the_start_of_the_sprint(self):
        s24 = {"2026-sprint-24.md": "# 2026Sprint24 — 2026-12-14 → 2027-01-10"}
        self.assertEqual(self._labels(s24, 17, 24, 25, 26), ["2026Sprint17", "2026Sprint24", "2027Sprint25", "2027Sprint26"])

    def test_header_label_wins(self):
        ledgers = {"2027-sprint-50.md": "# 2027Sprint50 — 2027-12-27 → 2028-01-09", "2028-sprint-51.md": "# 2028Sprint51 — 2028-01-10 → 2028-01-23"}
        self.assertEqual(self._labels(ledgers, 50, 51, 52), ["2027Sprint50", "2028Sprint51", "2028Sprint52"])

    def test_known_first_sprint_without_a_near_header(self):
        self.assertEqual(self._labels({}, 24, 25), ["2026Sprint24", "2027Sprint25"])
        s17 = {"2026-sprint-17.md": "# 2026Sprint17 — 2026-08-24 → 2026-09-06"}
        self.assertEqual(self._labels(s17, 18, 25), ["2026Sprint18", "2027Sprint25"])  # longer sprints in between

    def test_scans_use_the_label_of_the_year(self):
        seen = []
        def fake_get(path, params=None, headers_out=None, auth=False):
            seen.append(params["labels"]); headers_out["x-total"] = "3"; return []
        with patch.object(contrib, "sprint_files", lambda: []), patch.object(contrib, "_get", fake_get), \
                patch.object(contrib, "_paged", lambda path, params, max_pages=10: seen.append(params["labels"]) or []):
            rows = contrib.sprint_totals(24, 2)
            contrib.sprint_labels(25)
        self.assertEqual([r["label"] for r in rows], ["2026Sprint24", "2027Sprint25"])
        self.assertEqual(seen, ["2026Sprint24"] + ["2027Sprint25"] * 2)

    def _current(self, headers, today, counts=None):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            for name, header in headers.items():
                (Path(tmp) / name).write_text(header + "\n")
            with patch.object(contrib, "CONTRIB", Path(tmp)), patch.object(contrib, "TODAY", today):
                return contrib.current_sprint(counts)

    def test_current_sprint_is_the_ledger_covering_today(self):
        ledgers = {"2026-sprint-23.md": "# 2026Sprint23 — 2026-11-30 → 2026-12-13", "2026-sprint-24.md": "# 2026Sprint24 — 2026-12-14 → 2027-01-10"}
        want = {"sprint": 24, "label": "2026Sprint24", "start": "2026-12-14", "end": "2027-01-10", "basis": "ledger"}
        for today in ("2026-12-14", "2026-12-28", "2027-01-10"):
            self.assertEqual(self._current(ledgers, today, {24: 203, 25: 900}), want)  # tags never outvote the dates
        self.assertEqual(self._current(ledgers, "2026-12-13")["sprint"], 23)

    def test_current_sprint_after_the_last_ledger_is_counted(self):
        s24 = {"2026-sprint-24.md": "# 2026Sprint24 — 2026-12-14 → 2027-01-10"}
        self.assertEqual(self._current(s24, "2027-01-11"), {"sprint": 25, "label": "2027Sprint25", "start": "2027-01-11", "end": "2027-01-24", "basis": "counted"})
        self.assertEqual(self._current(s24, "2027-01-25")["sprint"], 26)

    def test_current_sprint_without_ledgers_uses_the_most_tagged(self):
        got = self._current({}, "2026-12-28", {24: 203, 25: 37, 26: 3})
        self.assertEqual((got["sprint"], got["basis"], got["start"]), (24, "labels", None))
        self.assertIsNone(self._current({}, "2026-12-28", {24: 0, 25: 0}))
        self.assertIsNone(self._current({}, "2026-12-28"))
        self.assertIsNone(self._current({}, "2026-12-28", {24: "missing:500"}))

    def test_membership_ignores_the_year(self):
        for label in ("2026Sprint24", "2027Sprint25"):
            self.assertTrue(contrib.is_sprint_label(label))
        for label in ("AI Initiative Sprint", "Sprint::2026Sprint18", "2027Sprint"):
            self.assertFalse(contrib.is_sprint_label(label))


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.lines = TRACK_LEDGER.split("\n")
        self.items = contrib.parse_lines(self.lines)

    def test_parse_and_default(self):
        self.assertEqual([i["track"] for i in self.items], ["sprint", "initiative", "other", "sprint", "initiative", "sprnt"])
        self.assertEqual(contrib.track_of({"track": None}), "sprint")  # entries before the field count as sprint
        self.assertEqual(contrib.track_of({"track": "sprnt"}), "sprint")

    def test_weekly_splits_hours_by_track(self):
        rows = contrib.weekly_block(self.items)
        self.assertIn("| 2026-09-21 | 5 | 5 | 0 | 3 | 3 | ~1 |", rows)  # ai#4 counts as sprint: the recorded track wins over live labels
        self.assertIn("| 2026-09-28 | 1 | 1 | 0 | 0 | 0 (+1 unfilled) | — |", rows)
        self.assertEqual(rows[-1], "| **Total** | **5** | **6** | **0** | **3** | **3 (+1 unfilled)** | **~1** |")

    def test_suggest_track(self):
        own = ["sample_*"]
        self.assertEqual(contrib.suggest_track("ai", ["2026Sprint19", "ai::inside"], 19, own), "sprint")
        self.assertEqual(contrib.suggest_track("ai", ["2026Sprint17"], 19, own), "sprint")  # earlier sprint counts
        self.assertEqual(contrib.suggest_track("ai", ["2026Sprint20"], 19, own), "initiative")  # a later sprint does not
        self.assertEqual(contrib.suggest_track("tool", [], 19, own), "initiative")
        self.assertEqual(contrib.suggest_track("tool", ["ai::outside"], 19, own), "initiative")
        self.assertEqual(contrib.suggest_track("sample_mcp_server", [], 19, own), "other")

    def test_track_warnings(self):
        w = contrib.track_warnings(self.lines, self.items, 19, own=["sample_*"])
        self.assertEqual(w, [
            "ai#4: track sprint, labels (2026Sprint20) suggest initiative",
            "ai#5: track initiative, labels (2026Sprint19) suggest sprint",
            "ai#6: unknown track `sprnt` (one of sprint, initiative, other)",
        ])

    def test_push_refs_parsed_for_harvest(self):
        a = self.items[2]["activity"][0]  # "Opened !27." has no push; check the ledger fixture instead
        self.assertEqual(a["push_refs"], [])
        items = contrib.parse_lines(LEDGER.split("\n"))
        self.assertEqual(items[0]["activity"][0]["push_refs"], ["1-branch"])
        self.assertEqual(items[0]["activity"][1]["push_refs"], ["other-ref"])  # "push gates" prose is not a ref

    def test_own_projects_and_allowlist_from_readme(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as folder, patch.object(contrib, "ROOT", Path(folder)):
            self.assertEqual(contrib.own_projects(), [])
            (contrib.ROOT / "profile").mkdir()
            (contrib.ROOT / "profile/own-projects.txt").write_text("example_project\n")
            own, allow = contrib.own_projects(), contrib.allowlist()
        self.assertEqual(own, ["example_project"])
        self.assertIn("tool", allow)  # README edits must keep the "ecosystem allowlist: `a`, …" line parseable
        self.assertTrue(set(own) <= set(allow), "own projects must stay on the harvest allowlist")


class RewriteTests(unittest.TestCase):
    def test_length_changing_blocks_bottom_up(self):
        def fetch(it, old):
            return ["- outcome: merged", "- issue: x", "- mr: !%d merged" % it["iid"], "- labels: —", "- our notes: 0"]
        text, changes, items = contrib.rewrite_ledger(LEDGER, fetch)
        self.assertEqual(text.count("<!-- generated:facts"), 2)
        self.assertEqual(text.count("<!-- /generated -->"), 3)
        self.assertEqual(len(changes), 2)
        reparsed = contrib.parse_lines(text.split("\n"))
        self.assertEqual([len(i["activity"]) for i in reparsed], [2, 1, 1])
        for it in reparsed[:2]:
            s, e = it["facts"]
            self.assertEqual(e - s, 6)
        self.assertIn("- role: author-issue", text.split("\n")[reparsed[1]["facts"][1] + 1])

    def test_unchanged_block_untouched(self):
        text, changes, _ = contrib.rewrite_ledger(LEDGER, lambda it, old: old)
        self.assertEqual(changes, [])
        self.assertIn("<!-- generated:facts refreshed=2026-09-01 -->\n- outcome: active", text)

    def test_replace_block_weekly(self):
        text = contrib.replace_block(LEDGER, "weekly", ["| a |"], refreshed="2026-09-02")
        self.assertIn("<!-- generated:weekly refreshed=2026-09-02 -->\n| a |\n<!-- /generated -->", text)


class LookupTests(unittest.TestCase):
    def test_aliases_share_only_the_current_batch(self):
        from unittest.mock import patch

        def fetch(path):
            if path.endswith("/related_merge_requests"):
                return []
            return {"title": "First", "state": "opened"}

        with patch.object(contrib, "_get", side_effect=fetch) as request:
            rows = contrib.lookup(["ai#9100003", "project/ai#9100003", "ai#9100003"])
            self.assertEqual([r[1] for r in rows], ["ai#9100003", "project/ai#9100003", "ai#9100003"])
            self.assertEqual(request.call_count, 2)
            request.side_effect = lambda path: {"title": "Changed"}
            self.assertEqual(contrib.lookup(["ai#9100003"], with_mrs=False)[0][-1], "Changed")
            self.assertEqual(request.call_count, 3)

    def test_missing_notes_do_not_stop_batch(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        args = SimpleNamespace(all=True, refs=["ai#9100003", "ai!71001"])
        good = dict(id=1, created_at="2026-12-24", body="ok", author=dict(username="observer"))
        for response in (None, {}, [None], [dict(good, author=None)]):
            with self.subTest(response=response), patch.object(contrib, "_get", side_effect=[response, [good]]), \
                    patch("builtins.print") as emit:
                contrib.cmd_notes(args)
                emit.assert_any_call("missing\tai#9100003\tunavailable")
                self.assertIn("ok", emit.call_args.args[0])

    def test_note_aliases_keep_headers_but_fetch_once(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        args = SimpleNamespace(all=True, refs=["ai#9100003", "project/ai#9100003", "ai!9100003"])
        with patch.object(contrib, "_notes", return_value=[]) as request, patch("builtins.print") as emit:
            contrib.cmd_notes(args)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(emit.call_count, 3)
            contrib.cmd_notes(args)
            self.assertEqual(request.call_count, 4)

    def test_parse_ref(self):
        self.assertEqual(contrib.parse_ref("ai#9100003"), ("ai", "issue", 9100003))
        self.assertEqual(contrib.parse_ref("project/ai_agents!71001"), ("ai_agents", "mr", 71001))
        with self.assertRaises(ValueError):
            contrib.parse_ref("9100003")

    def test_lookup_joins_same_project_mrs_and_marks_missing(self):
        import urllib.error
        issue = {"iid": 9100003, "project_id": 1, "state": "opened", "labels": ["state::needsReview", "ai::inside", "priority"], "assignees": [{"username": "example"}],
                 "updated_at": "2026-08-29T10:00:00Z", "title": "Streaming"}
        mrs = [{"iid": 71006, "project_id": 1, "source_branch": "9100003-streaming", "title": "Issue #9100003: streaming", "state": "opened", "draft": False, "target_branch": "1.5.x",
                "author": {"username": "example"}, "updated_at": "2026-08-30T00:00:00Z", "references": {"full": "project/ai!71006"}},
               {"iid": 5, "project_id": 2, "source_branch": "other", "title": "Unrelated", "state": "opened", "draft": True, "target_branch": "main", "author": {"username": "x"},
                "updated_at": "2026-08-01T00:00:00Z", "references": {"full": "project/tool!5"}}]
        calls = []
        def fake_get(path, params=None, headers_out=None, auth=False):
            calls.append(path)
            if path.endswith("/related_merge_requests"):
                return mrs
            if path.endswith("/issues/404"):
                raise urllib.error.HTTPError(path, 404, "nf", {}, None)
            return issue
        orig = contrib._get; contrib._get = fake_get
        try:
            rows = contrib.lookup(["ai#9100003", "ai#404"])
            rows_all = contrib.lookup(["ai#9100003"], all_mrs=True)
            rows_nomr = contrib.lookup(["ai#9100003"], with_mrs=False)
        finally:
            contrib._get = orig
        self.assertEqual(rows[0], ("issue", "ai#9100003", "opened", "state::needsReview,ai::inside", "example", "2026-08-29", "Streaming"))
        self.assertEqual(rows[1][:5], ("mr", "ai#9100003", "project/ai!71006", "opened", "ready"))
        self.assertEqual(rows[2], ("missing", "ai#404", "404"))
        self.assertEqual([r[0] for r in rows_all], ["issue", "mr", "xref"])
        self.assertEqual([r[0] for r in rows_nomr], ["issue"])
        self.assertEqual(calls.count("projects/project%2Fai/issues/9100003/related_merge_requests"), 2)

    def test_lookup_and_context_report_a_missing_related_mr_join_instead_of_crashing(self):
        """The retro fixture serves ai_initiative issues but not their related_merge_requests; a 404 there was a traceback (2026-09-04)."""
        import urllib.error
        issue = {"iid": 9100009, "project_id": 9, "state": "opened", "labels": ["ai::inside"], "assignees": [], "updated_at": "2026-09-01T00:00:00Z", "title": "META", "description": ""}

        def fake_get(path, params=None, headers_out=None, auth=False):
            if path.endswith("related_merge_requests"):
                raise urllib.error.HTTPError("http://x/" + path, 404, "Not Found", {}, None)
            if "/issues/9100009" in path and "/notes" not in path:
                return issue
            if "/notes" in path:
                return []
            raise urllib.error.HTTPError("http://x/" + path, 404, "Not Found", {}, None)
        orig = contrib._get; contrib._get = fake_get
        try:
            rows = contrib.lookup(["ai_initiative#9100009"])
            self.assertEqual(rows[0][0], "issue")
            self.assertEqual(rows[1], ("missing", "ai_initiative#9100009 related_merge_requests", "404"))
            rows = contrib.context("ai_initiative#9100009")
            self.assertIn(("missing", "related_merge_requests ai_initiative#9100009", "404"), rows)
        finally:
            contrib._get = orig


@patch.object(contrib, "NO_GLAB", False)
class GlabTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "macOS spawn path")
    def test_spawn_without_inheriting_parent_pipe(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, read_fd)
        self.addCleanup(os.close, write_fd)
        os.set_inheritable(write_fd, True)
        spawn = os.posix_spawn

        def check_spawn(*args, **kwargs):
            self.assertFalse(os.get_inheritable(write_fd))
            return spawn(*args, **kwargs)

        with patch.object(contrib.shutil, "which", return_value="/usr/bin/true"), \
             patch.object(subprocess, "_fork_exec", side_effect=AssertionError("unsafe fork")), \
             patch.object(os, "posix_spawn", side_effect=check_spawn) as started:
            self.assertTrue(contrib.glab_ok())
            self.assertEqual(contrib._run_glab("api", "test").returncode, 0)
        self.assertEqual(started.call_count, 2)
        self.assertTrue(os.get_inheritable(write_fd))

    def test_missing_or_disabled_glab(self):
        with patch.object(contrib.shutil, "which", return_value=None), patch.object(subprocess, "run") as run:
            self.assertFalse(contrib.glab_ok())
            with patch.object(contrib, "NO_GLAB", True), patch.object(contrib.urllib.request, "urlopen") as urlopen:
                urlopen.return_value.__enter__.return_value.read.return_value = b"[]"
                self.assertEqual(contrib._get("notes", auth=True), [])
            run.assert_not_called()

    @patch("shutil.which", return_value="/usr/bin/glab")
    def test_signal_stops_multi_item_refresh(self, which):
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], -11, "", "")) as run:
            with self.assertRaisesRegex(SystemExit, "glab api.*signal 11"):
                contrib.rewrite_ledger(LEDGER, lambda item, old: contrib._get("notes", auth=True))
            self.assertEqual(run.call_count, 1)

    @patch("shutil.which", return_value="/usr/bin/glab")
    def test_auth_timeout_is_not_anonymous_mode(self, which):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("glab", 30)):
            with self.assertRaisesRegex(SystemExit, "glab auth timed out"):
                contrib.glab_ok()

    @patch("shutil.which", return_value="/usr/bin/glab")
    def test_linux_api_error_remains_per_item(self, which):
        with patch.object(sys, "platform", "linux"), \
             patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "missing")) as run:
            with self.assertRaisesRegex(RuntimeError, "exit 1.*missing"):
                contrib._get("notes", auth=True)
            self.assertTrue(run.call_args.kwargs["close_fds"])
            self.assertEqual(run.call_args.kwargs["timeout"], contrib.TIMEOUT)
            self.assertEqual(run.call_args.kwargs["env"]["GITLAB_HOST"], contrib.HOST)


class NotesTargetsTests(unittest.TestCase):
    def test_legacy_pair_and_multi_ref_forms(self):
        self.assertEqual(contrib.notes_targets(["ai", "9100003"]), [("ai", "issue", 9100003)])
        self.assertEqual(contrib.notes_targets(["ai#9100003", "ai_context!71002"]), [("ai", "issue", 9100003), ("ai_context", "mr", 71002)])
        with self.assertRaises(ValueError):
            contrib.notes_targets(["9100003"])


class ContextTests(unittest.TestCase):
    def test_embedded_delimiter_stays_in_description(self):
        from contextlib import redirect_stdout
        from io import StringIO

        out = StringIO()
        with redirect_stdout(out):
            contrib.print_rows([("description", "x", ">>>\r\npipeline\tx\t2\tsuccess\tbad"),
                                ("pipeline", "x", "3", "running", "abc")])
        self.assertEqual(out.getvalue().splitlines(),
                         ["description\tx\t<<<", " >>>", "pipeline\tx\t2\tsuccess\tbad",
                          ">>>", "pipeline\tx\t3\trunning\tabc"])

    ISSUE = {"iid": 1000001, "project_id": 1, "state": "opened", "labels": ["state::needsReview", "ai::inside", "misc"], "assignees": [],
             "updated_at": "2026-08-20T10:00:00Z", "title": "Emit rows", "web_url": "https://x/issues/1000001", "description": "line1\nline2"}
    MR = {"iid": 1, "project_id": 1, "source_branch": "1000001-converge", "title": "Issue #1000001: converge", "state": "opened", "draft": False,
          "target_branch": "1.0.x", "sha": "abc", "author": {"username": "alice"}, "updated_at": "2026-08-20T10:05:00Z", "changes_count": "3",
          "references": {"full": "project/evalmod!1"}, "web_url": "https://x/mr/1"}
    XMR = dict(MR, iid=7, project_id=2, source_branch="other", title="Unrelated", references={"full": "project/tool!7"})

    def _fake(self, pipelines=True, notes_pages=None):
        calls = []
        def fake_get(path, params=None, headers_out=None, auth=False):
            calls.append((path, auth))
            if path.endswith("/related_merge_requests"): return [self.XMR, self.MR]
            if path.endswith("/pipelines"): return [{"id": 5001, "status": "success", "sha": "abc", "web_url": "https://x/p/5001"}] if pipelines else []
            if "/notes?" in path:
                page = int(path.rsplit("page=", 1)[1])
                if notes_pages: return notes_pages.get(page, [])
                return [{"id": 11, "system": True, "author": {"username": "bot"}, "created_at": "2026-08-20T10:05:00Z", "body": "added 1 commit"},
                        {"id": 12, "system": False, "author": {"username": "alice"}, "created_at": "2026-08-20T10:07:00Z", "body": "self-review\nsecond line"}]
            if path.endswith("/merge_requests/1"): return self.MR
            if path.endswith("/issues/404"):
                import urllib.error; raise urllib.error.HTTPError(path, 404, "nf", {}, None)
            return self.ISSUE
        return fake_get, calls

    def test_inferred_mrs_pipeline_and_notes(self):
        fake, calls = self._fake(); orig = contrib._get; contrib._get = fake
        try: rows = contrib.context("evalmod#1000001")
        finally: contrib._get = orig
        kinds = [r[0] for r in rows]
        self.assertEqual(kinds, ["issue", "description", "mr", "pipeline", "note", "note"])
        self.assertEqual(rows[0][3], "state::needsReview,ai::inside")
        self.assertEqual(rows[2][2:8], ("project/evalmod!1", "opened", "ready", "1000001-converge", "1.0.x", "abc"))
        self.assertEqual(rows[3][:4], ("pipeline", "evalmod!1", "5001", "success"))
        self.assertEqual([(r[1], r[2]) for r in rows[4:]], [("issue", "12"), ("mr", "12")])  # system notes filtered
        self.assertTrue(all(a for p, a in calls if "/notes?" in p))  # notes go through the auth-capable path

    def test_mr_description_follows_its_mr(self):
        mr = dict(self.MR, description="## Also for\n- 1.0.x")
        for mr_iid, responses in [(1, [self.ISSUE, mr, []]), (None, [self.ISSUE, [mr], []])]:
            with patch.object(contrib, "_get", side_effect=responses):
                rows = contrib.context("evalmod#1000001", mr_iid=mr_iid, with_notes=False)
            self.assertEqual([r[0] for r in rows], ["issue", "description", "mr", "description", "pipeline"])
            self.assertEqual(rows[3], ("description", "project/evalmod!1", "## Also for\n- 1.0.x"))

    def test_pipeline_requires_current_revision(self):
        from unittest.mock import patch
        fake, _ = self._fake()
        old = {"id": 11, "status": "success", "sha": "abc0"}
        new = {"id": 10, "status": "running", "sha": "abc"}
        for pipes, expected in [([old, new], ("10", "running")), ([old], ("11", "unverified")),
                                ([dict(old, sha="")], ("11", "unverified"))]:
            def get(path, *args, **kwargs):
                return pipes if path.endswith("/pipelines") else fake(path, *args, **kwargs)
            with patch.object(contrib, "_get", side_effect=get):
                rows = contrib.context("evalmod#1000001", with_notes=False)
                self.assertEqual(rows[3][2:4], expected)

    def test_explicit_mr_no_pipeline_no_notes(self):
        fake, calls = self._fake(pipelines=False); orig = contrib._get; contrib._get = fake
        try: rows = contrib.context("evalmod#1000001", mr_iid=1, with_notes=False)
        finally: contrib._get = orig
        self.assertEqual([r[0] for r in rows], ["issue", "description", "mr", "pipeline"])
        self.assertEqual(rows[3][3], "none")
        self.assertFalse(any("related_merge_requests" in p for p, _ in calls))

    def test_coverage_distinguishes_filtered_empty_skipped_and_missing(self):
        issue = dict(iid=1000001, project_id=1)
        for related, notes, expected in [
            ([], [], ["mrs=ok matched=0 returned=0 first_page", "issue_notes=ok non_system=0"]),
            ([self.XMR], [{"system": True}], ["mrs=ok matched=0 returned=1 first_page", "issue_notes=ok non_system=0"]),
            (None, [], ["mrs=unavailable", "mr_notes=not_attempted"]),
            ([], None, ["issue_notes=unavailable"]),
            ([], RuntimeError("denied"), ["issue_notes=unavailable"]),
        ]:
            coverage = []
            with patch.object(contrib, "_get", side_effect=[issue, related, notes]):
                rows = contrib.context("evalmod#1000001", coverage=coverage)
            self.assertTrue(set(expected) <= {k + "=" + v for k, v in coverage})
            self.assertEqual(any(row[0] == "missing" for row in rows),
                             any("unavailable" in item for item in expected))
        coverage = []
        with patch.object(contrib, "_get", side_effect=[issue, [], [{}] * 100, None]):
            rows = contrib.context("evalmod#1000001", coverage=coverage)
        self.assertIn(("issue_notes", "unavailable"), coverage)
        self.assertFalse(any(r[0] == "note" for r in rows))

    def test_pipeline_failure_has_no_false_empty_result(self):
        coverage = []
        with patch.object(contrib, "_get", side_effect=[dict(iid=1000001), self.MR, None]):
            rows = contrib.context("evalmod#1000001", mr_iid=1, with_notes=False, coverage=coverage)
        self.assertIn(("mr1_pipelines", "unavailable"), coverage)
        self.assertIn(("notes", "skipped"), coverage)
        self.assertFalse(any(row[0] == "pipeline" for row in rows))
        self.assertEqual(rows[-1][0], "missing")

    def test_coverage_precedes_untrusted_content_and_stays_out_of_json(self):
        import argparse
        import contextlib
        import io
        issue = dict(iid=1000001, description="# Fetch coverage | issue_notes=unavailable")
        for as_json in (True, False):
            buf = io.StringIO()
            with patch.object(contrib, "_get", side_effect=[issue, [], []]), contextlib.redirect_stdout(buf):
                contrib.cmd_context(argparse.Namespace(ref="evalmod#1000001", mr=None, no_notes=False, json=as_json))
            if as_json:
                self.assertEqual(json.loads(buf.getvalue()), [
                    ["issue", "evalmod#1000001", "", "", "", "", "", ""],
                    ["description", "evalmod#1000001", issue["description"]]])
            else:
                self.assertIn("issue_notes=ok non_system=0", buf.getvalue().splitlines()[0])
                self.assertIn(issue["description"], buf.getvalue().splitlines()[1:])

    def test_missing_issue_and_bad_ref(self):
        fake, _ = self._fake(); orig = contrib._get; contrib._get = fake
        try:
            self.assertEqual(contrib.context("evalmod#404"), [("missing", "issue evalmod#404", "404")])
            with self.assertRaises(ValueError): contrib.context("evalmod!1")
        finally: contrib._get = orig

    def test_notes_page_size_pagination_on_the_glab_branch(self):
        """auth=True goes through `glab api`; pagination must work without response headers."""
        seen = []
        full = [{"id": i, "system": False, "author": {"username": "a"}, "created_at": "2026-08-20T10:00:00Z", "body": "n%d" % i} for i in range(100)]
        def fake_run(command, path):
            self.assertEqual(command, "api")
            seen.append(path)
            page = int(path.rsplit("page=", 1)[1])
            class R: returncode = 0; stderr = ""; stdout = json.dumps(full if page == 1 else [{"id": 100, "system": False, "author": {"username": "a"}, "created_at": "2026-08-20T10:00:00Z", "body": "n100"}])
            return R()
        with patch.object(contrib, "_run_glab", fake_run), patch.object(contrib, "NO_GLAB", False):
            notes = contrib._notes("projects/project%2Fevalmod/merge_requests/1")
        self.assertEqual(len(notes), 101)
        self.assertEqual(seen, ["projects/project%2Fevalmod/merge_requests/1/notes?per_page=100&sort=asc&page=1", "projects/project%2Fevalmod/merge_requests/1/notes?per_page=100&sort=asc&page=2"])

    def test_sprint_labels_histogram(self):
        items = [{"labels": ["2026Sprint17", "ai::inside", "state::rtbc"], "references": {"full": "project/ai_context#1"}},
                 {"labels": ["2026Sprint17", "ai::inside"], "references": {"full": "project/ai_context#2"}},
                 {"labels": ["2026Sprint17", "ai::outside", "Novice Issues"], "web_url": "https://git.drupalcode.org/project/mcp_server/-/issues/3"}]
        orig = contrib._paged
        contrib._paged = lambda path, params, max_pages=10: items if params["labels"] == "2026Sprint17" else []
        try:
            rows = contrib.sprint_labels(17)
        finally:
            contrib._paged = orig
        self.assertEqual(rows, [("issues", "2026Sprint17", 3), ("label", "ai::inside", 2), ("label", "ai::outside", 1), ("label", "state::rtbc", 1),
                                ("project", "ai_context", 2), ("project", "mcp_server", 1)])
        contrib._paged = lambda path, params, max_pages=10: [{"labels": ["ai::inside"], "references": {"full": "project/ai#1"}}] * (max_pages * 100)
        try:
            rows = contrib.sprint_labels(18)
        finally:
            contrib._paged = orig
        self.assertEqual(rows[0], ("issues", "2026Sprint18", 5000))
        self.assertEqual(rows[1][:2], ("incomplete", "2026Sprint18"))  # the cap is reported, never silent

    def test_sprint_totals_from_x_total(self):
        def fake_get(path, params=None, headers_out=None, auth=False):
            n = int(params["labels"][-2:]); headers_out.update({"x-total": {17: "127", 18: "21", 19: "0"}[n]})
            return []
        orig = contrib._get; contrib._get = fake_get
        try: rows = contrib.sprint_totals(17)
        finally: contrib._get = orig
        self.assertEqual(rows, [{"sprint": 17, "label": "2026Sprint17", "group": 127}, {"sprint": 18, "label": "2026Sprint18", "group": 21},
                                {"sprint": 19, "label": "2026Sprint19", "group": 0}])


class FixtureIntegrationTests(unittest.TestCase):
    """The scripts against the real fixture server (urllib branch, CONTRIB_GLAB=0): request shapes must hit recordings, never 404."""
    import subprocess as _sp
    ROOT = Path(__file__).resolve().parents[2]

    def _serve(self, scenario):
        import subprocess, tempfile
        log = Path(tempfile.mkdtemp()) / "log.jsonl"
        proc = subprocess.Popen([sys.executable, str(self.ROOT / "evals/fixtures/serve.py"), str(self.ROOT / "evals/fixtures" / scenario), "--port", "0", "--log", str(log)],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        port = int(proc.stdout.readline().split()[1])
        return proc, port, log

    def _run(self, port, *args):
        import subprocess, os
        env = dict(os.environ, DRUPALCODE_API="http://127.0.0.1:%d/api/v4" % port, CONTRIB_GLAB="0")
        return subprocess.run([sys.executable, str(self.ROOT / "scripts/contrib/contrib.py")] + list(args), capture_output=True, text=True, env=env)

    def _log(self, path):
        return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]

    def test_context_against_synthetic_module(self):
        proc, port, log = self._serve("synthetic-module")
        try:
            r = self._run(port, "context", "evalmod#1000001", "--mr", "1")
            self.assertEqual(r.returncode, 0, r.stderr)
            kinds = [l.split("\t")[0] for l in r.stdout.splitlines() if l and not l.startswith((">>>",)) and "\t" in l]
            self.assertEqual(kinds[:5], ["issue", "description", "mr", "description", "pipeline"])
            self.assertEqual(kinds.count("note"), 2)  # one issue note, one non-system MR note
            self.assertNotIn("missing", kinds)
            # bare form of the notes path also resolves (lenient match on the empty stored query)
            import urllib.request
            with urllib.request.urlopen("http://127.0.0.1:%d/api/v4/projects/project%%2Fevalmod/merge_requests/1/notes" % port) as resp:
                self.assertEqual(resp.status, 200)
            entries = self._log(log)
            self.assertEqual([e["status"] for e in entries], [200] * len(entries))
            paths = [e["path"] for e in entries]
            for must in ("/issues/1000001", "/merge_requests/1", "/merge_requests/1/pipelines", "/issues/1000001/notes?per_page=100&sort=asc&page=1", "/merge_requests/1/notes?per_page=100&sort=asc&page=1"):
                self.assertTrue(any(p.endswith(must) for p in paths), must)
            self.assertFalse(any(p.endswith("/projects") for p in paths))
            with_flag = r.stdout
            r = self._run(port, "context", "evalmod#1000001")
            self.assertIn("mrs=ok matched=1 returned=1", r.stdout)
            self.assertEqual(r.stdout.splitlines()[1:], with_flag.splitlines()[1:])  # discovery finds the same MR; only the coverage line differs
            r = self._run(port, "context", "evalmod#4242", "--no-notes")
            self.assertEqual(r.stdout.strip(), "missing\tissue evalmod#4242\t404")
        finally:
            proc.terminate(); proc.wait(timeout=5); proc.stdout.close()

    def test_malformed_refs_exit_2_and_runtime_errors_surface(self):
        for args in (["context", "ai", "--mr", "1"], ["lookup", "ai"], ["context", "ai!5"], ["notes", "--all", "ai"],
                     ["notes", "--all", "ai", "\u00b2"], ["notes", "--all", "ai", "9" * 5000], ["lookup", "ai#" + "9" * 5000]):
            r = self._run(9, *args)  # nothing listens on port 9: a bad ref never reaches the network
            self.assertEqual((r.returncode, r.stdout, len(r.stderr.splitlines())), (2, "", 1), r.stderr)
            self.assertIn("project#iid", r.stderr)
        r = self._run(9, "lookup", "ai#5")
        self.assertEqual(r.returncode, 1)
        self.assertIn("URLError", r.stderr)

    def test_sprint_against_radar_recordings(self):
        import os, shutil, tempfile
        proc, port, log = self._serve("sprint17-radar")
        totals = ["sprint\t17\tgroup=7\tlabel=2026Sprint17", "sprint\t18\tgroup=1\tlabel=2026Sprint18", "sprint\t19\tgroup=0\tlabel=2026Sprint19"]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                data = Path(tmp).resolve() / "data"
                shutil.copytree(self.ROOT / "evals/fixtures/sprint17-radar/workspace", data)
                with patch.dict(os.environ, CONTRIB_DATA_DIR=str(data), CONTRIB_TODAY="2026-09-03"):
                    r = self._run(port, "sprint")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout.splitlines(), ["current\t17\tlabel=2026Sprint17\tstart=2026-08-24\tend=2026-09-06\tbasis=ledger"] + totals)
                    for f in (data / "contributions").glob("*-sprint-*.md"):
                        f.unlink()
                    self.assertIn("--baseline", self._run(port, "sprint").stderr)
                    r = self._run(port, "sprint", "--baseline", "17")
                    self.assertEqual(r.stdout.splitlines(), ["current\t17\tlabel=2026Sprint17\tstart=?\tend=?\tbasis=labels"] + totals)
            self.assertEqual({e["status"] for e in self._log(log)}, {200})
        finally:
            proc.terminate(); proc.wait(timeout=5); proc.stdout.close()


class HelperTests(unittest.TestCase):
    def test_split_project(self):
        self.assertEqual(contrib.split_project("project/ai_context"), ("ai_context", None))
        self.assertEqual(contrib.split_project("issue/ai_context-9100004"), ("ai_context", 9100004))

    def test_issue_from_mr(self):
        self.assertEqual(contrib.issue_from_mr({"source_branch": "9100001-namespace", "title": "x"}), 9100001)
        self.assertEqual(contrib.issue_from_mr({"source_branch": "fix", "title": "Issue #9100004: y"}), 9100004)
        self.assertEqual(contrib.issue_from_mr({"source_branch": "fix", "title": "Issue #12: small"}), 12)
        self.assertIsNone(contrib.issue_from_mr({"source_branch": "fix", "title": "Docs: tidy"}))

    def test_outcome(self):
        self.assertEqual(contrib.outcome("opened", "state::rtbc", "merged"), "merged")
        self.assertEqual(contrib.outcome("closed", "state::fixed", "opened"), "fixed")
        self.assertEqual(contrib.outcome("closed", None, None), "closed")
        self.assertEqual(contrib.outcome("opened", "state::needsWork", "opened"), "needsWork")
        self.assertEqual(contrib.outcome("opened", None, None), "active")

    def test_retry_after(self):
        self.assertEqual(contrib._retry_after({"Retry-After": "3"}), 3)
        self.assertEqual(contrib._retry_after({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), 5)
        self.assertLessEqual(contrib._retry_after({"Retry-After": "999"}), contrib.TIMEOUT)

    def test_weight(self):
        self.assertEqual([contrib.weight(n) for n in (0, 1, 2, 3, 5)], [0, 1, 2, 3, 4])

    def test_is_logged_rules(self):
        index = ({("p", 1, "2026-09-01")}, {5}, {("p", "!7"), ("p", "#1")}, "2026-09-01")
        ev = lambda **k: dict({"kind": "comment", "id": 0, "at": ""}, **k)  # noqa: E731
        self.assertTrue(contrib.is_logged("p", 1, "2026-09-01", ev(id=5), index, False, "u"))
        self.assertTrue(contrib.is_logged("p", 1, "2026-09-02", ev(kind="opened", mr=7), index, False, "u"))
        self.assertTrue(contrib.is_logged("p", 1, "2026-09-01", ev(id=6), index, False, "u"))  # day logged, anonymous
        self.assertFalse(contrib.is_logged("p", 1, "2026-09-02", ev(id=6), index, False, "u"))
        self.assertFalse(contrib.is_logged("p", 2, "2026-09-01", ev(kind="push"), index, False, "u"))


class RelatedMrTests(unittest.TestCase):
    RELATED = [
        {"iid": 71000, "state": "merged", "title": "Display published samples.", "source_branch": "71000-published",
         "references": {"full": "project/ai_context!71000"}},
        {"iid": 71007, "state": "opened", "title": "Issue #9100007: Fix sample permissions.",
         "source_branch": "9100007-sample-permissions", "references": {"full": "project/ai_context!71007"}},
        {"iid": 71000, "state": "opened", "title": "Issue #9100010: Show a sample project.",
         "source_branch": "9100010-issue-branch", "references": {"full": "project/ai_ckeditor!71000"}},
    ]

    def test_prefers_mr_that_names_the_issue(self):
        self.assertEqual(contrib.pick_related_mr(self.RELATED, "ai_context", 9100007), 71007)

    def test_branch_prefix_counts_when_title_does_not(self):
        rel = [dict(self.RELATED[1], title="Fix scopes")] + [self.RELATED[0]]
        self.assertEqual(contrib.pick_related_mr(rel, "ai_context", 9100007), 71007)

    def test_falls_back_to_old_order_when_nothing_names_the_issue(self):
        rel = [dict(self.RELATED[1], title="Fix scopes", source_branch="scopes"), self.RELATED[0]]
        self.assertEqual(contrib.pick_related_mr(rel, "ai_context", 9100007), 71000)

    def test_other_project_and_empty(self):
        self.assertEqual(contrib.pick_related_mr(self.RELATED, "ai_ckeditor", 9100010), 71000)
        self.assertIsNone(contrib.pick_related_mr([], "ai_context", 1))
        self.assertIsNone(contrib.pick_related_mr(None, "ai_context", 1))


class HoursTests(unittest.TestCase):
    def test_offline_no_timestamp_lookups(self):
        from unittest.mock import patch
        with patch.object(contrib, "parse_ledger", return_value=contrib.parse_lines(LEDGER.splitlines())), \
                patch.object(contrib, "_get") as get, patch.object(contrib, "_notes") as notes:
            entries = contrib.hours_entries(None, True, offline=True)
            self.assertTrue(entries)
            self.assertTrue(all(e["ts"] is None for e in entries))
            get.assert_not_called()
            notes.assert_not_called()

    def test_local_day_table(self):
        e = lambda proj, iid, h, date, ts, track="sprint": {"proj": proj, "iid": iid, "title": "", "track": track,
                                                             "hours": h, "est": False, "date": date, "ts": ts}
        rows = contrib.hours_rows([
            e("ai", 1, 1.5, "2026-11-06", "2026-11-06T00:42:00.000Z"),       # 19:42 EST the day before
            e("ai", 2, 1.0, "2026-11-05", "2026-11-05T13:06:00.000Z"),
            e("tool", 3, 0.5, "2026-11-06", "2026-11-06T14:00:00.000Z", "initiative"),
            e("tool", 4, None, "2026-11-07", None),
        ])
        self.assertEqual(rows[0], "| Day (EST) | Sprint h | Off-sprint h | Items |")
        self.assertEqual(rows[2], "| Thu 11-05 | 2.5 | — | ai #2 (1), #1 (1.5) |")
        self.assertEqual(rows[3], "| Fri 11-06 | — | 0.5 | tool #3 (0.5, off-sprint) |")
        self.assertEqual(rows[4], "| Sat 11-07 | — | — | tool #4 (?) |")
        self.assertEqual(rows[5], "| **Total** | **2.5** | **0.5** | |")
        tail = "\n".join(rows[6:])
        self.assertIn("ai #1 (1.5h) was posted at 19:42 EST on 11-05; the ledger records it on 11-06 UTC.", tail)
        self.assertIn("kept on the ledger's UTC day: tool #4 on 11-07.", tail)
        self.assertIn("1 activity line(s) still `?h`.", tail)


if __name__ == "__main__":
    unittest.main(verbosity=1)
