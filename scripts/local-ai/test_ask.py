#!/usr/bin/env python3
"""Offline tests for ask.py (stub LM Studio, no model call). Run: python3 scripts/local-ai/test_ask.py"""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ask  # noqa: E402

REQUESTS = []
REPLY = {"text": "answer", "content": "chat answer"}


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        REQUESTS.append((self.path, body))
        if self.path == "/v1/completions":
            out = {"choices": [{"text": REPLY["text"]}], "usage": {"prompt_tokens": 10, "completion_tokens": 3}}
        else:
            out = {"choices": [{"message": {"content": REPLY["content"], "reasoning_content": "hidden draft"}}], "usage": {}}
        out["model"] = REPLY.get("model", body["model"])
        out["choices"][0]["finish_reason"] = REPLY.get("finish_reason", "stop")
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class AskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.lms = Path(cls.tmp.name) / "lms"
        cls.lms.write_text('#!/bin/sh\necho \'[{"contextLength":65536,"identifier":"qwen3.8-27b"},{"contextLength":65536,"identifier":"qwen3-coder-next"}]\'\n')
        cls.lms.chmod(cls.lms.stat().st_mode | stat.S_IXUSR)
        cls.input = Path(cls.tmp.name) / "in.txt"
        cls.input.write_text("thread text")
        ask.BASE_URL = f"http://127.0.0.1:{cls.server.server_address[1]}"
        ask.LMS = str(cls.lms)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def setUp(self):
        REQUESTS.clear()
        REPLY.update(text="answer", content="chat answer")

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = ask.main(list(argv))
            except SystemExit as exit_:
                code = exit_.code
        return code, out.getvalue(), err.getvalue()

    def test_thinking_off_renders_a_closed_think_block_on_the_completions_endpoint(self):
        code, out, err = self.run_main("thread", str(self.input))
        self.assertEqual((code, out), (0, "answer\n"))
        path, body = REQUESTS[0]
        self.assertEqual(path, "/v1/completions")
        self.assertTrue(body["prompt"].endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n"))
        self.assertIn("<|im_start|>user\nthread text<|im_end|>", body["prompt"])
        self.assertNotIn("Reasoning effort", body["prompt"])
        self.assertIn("thinking off", err)

    def test_low_adds_the_effort_sentence_and_drops_the_reasoning_from_the_answer(self):
        REPLY["text"] = "weighing it\n</think>\n\nshort answer"
        code, out, _ = self.run_main("lint", "--thinking", "low", str(self.input))
        self.assertEqual((code, out), (0, "short answer\n"))
        prompt = REQUESTS[0][1]["prompt"]
        self.assertIn("<|im_start|>system\nReasoning effort is set to low.", prompt)
        self.assertTrue(prompt.endswith("<|im_start|>assistant\n<think>\n"))

    def test_reasoning_that_never_closes_is_no_answer(self):
        REPLY["text"] = "still thinking"
        code, out, err = self.run_main("trace", "--thinking", "medium", str(self.input))
        self.assertEqual((code, out), (5, ""))
        self.assertIn("no answer", err)

    def test_chat_uses_server_default_even_for_known_profiles(self):
        for name in (ask.DEFAULT_MODEL, "qwen3.8-flash-next", "qwen3.8-27b-mlx"):
            with patch.object(ask, "DEFAULT_MODEL", name), patch.object(ask, "render_qwen", side_effect=AssertionError), \
                    patch.object(ask, "loaded_models", return_value={name: 65536}):
                code, out, err = self.run_main("thread", "--chat", str(self.input))
            self.assertEqual((code, out), (0, "chat answer\n"))
            self.assertIn("chat · reasoning default", err)
            path, body = REQUESTS[-1]
            self.assertEqual((path, body["model"]), ("/v1/chat/completions", name))
            self.assertNotIn("reasoning_effort", body)
        code, _, _ = self.run_main("thread", "--chat", "--thinking", "off", str(self.input))
        self.assertEqual((code, len(REQUESTS)), (2, 3))

    def test_chat_drops_reasoning_and_incomplete_answers(self):
        for update in (dict(content=""), dict(content="<think>hidden draft</think>answer"),
                       dict(content="hidden draft</think>answer"), dict(finish_reason="length")):
            with patch.dict(REPLY, update):
                code, out, err = self.run_main("thread", "--chat", str(self.input))
            self.assertEqual((code, out), (5, ""))
            self.assertNotIn("hidden draft", err)
            self.assertNotIn("--thinking", err)

    def test_other_models_use_chat_completions(self):
        code, out, err = self.run_main("commit", "--model", "qwen3-coder-next", str(self.input))
        self.assertEqual((code, out), (0, "chat answer\n"))
        self.assertEqual(REQUESTS[0][0], "/v1/chat/completions")
        self.assertIn("thinking n/a", err)

    def test_prompt_takes_every_positional_as_a_file(self):
        code, _, _ = self.run_main("--prompt", "List the handles.", str(self.input))
        self.assertEqual(code, 0)
        self.assertIn("List the handles.", REQUESTS[0][1]["prompt"])

    def test_model_not_loaded_exits_3_without_a_request(self):
        code, out, err = self.run_main("thread", "--model", "gpt-oss-20b", str(self.input))
        self.assertEqual((code, out, REQUESTS), (3, "", []))
        self.assertIn("not loaded", err)

    def test_oversized_input_exits_4_without_a_request(self):
        big = Path(self.tmp.name) / "big.txt"
        big.write_text("x" * (ask.MAX_INPUT_CHARS + 1))
        code, _, _ = self.run_main("lint", str(big))
        self.assertEqual((code, REQUESTS), (4, []))
        big.write_text("x" * (ask.MAX_THREAD_CHARS + 1))
        code, _, _ = self.run_main("thread", str(big))
        self.assertEqual((code, REQUESTS), (4, []))

    def test_thread_prints_script_state_itself_and_tells_the_model_not_to(self):
        ctx = Path(self.tmp.name) / "ctx.txt"
        ctx.write_text("issue\tai#1\topened\tstate::needsReview\t\t2026-11-12\tTitle\turl\n"
                       "mr\tai#1\tproject/ai!9\topened\tready\tsrc\t1.x\t8ac15d0a5e79e46ea18c\tauthor\t2026-11-12\t3\tTitle\turl\n"
                       "pipeline\tai!9\t77\tsuccess\t8ac15d0a5e79e46ea18c\turl\n"
                       "note\tmr\t5\tsam\t2026-11-01T10:00\t<<<\nhead is a1e0add2, all addressed\n>>>\n")
        code, out, _ = self.run_main("thread", str(ctx))
        self.assertEqual(code, 0)
        self.assertIn("mr project/ai!9 · opened · ready · head 8ac15d0a5e79 · updated 2026-11-12", out)
        self.assertIn("pipeline 77 · success · 8ac15d0a5e79", out)
        self.assertTrue(out.endswith("not verified):\nanswer\n"))
        self.assertIn("Do not give the issue state", REQUESTS[0][1]["prompt"])
        self.assertIn("say who claims it", REQUESTS[0][1]["prompt"])

    def test_plain_thread_text_gets_no_state_block_and_no_state_rule(self):
        code, out, _ = self.run_main("thread", str(self.input))
        self.assertEqual(out, "answer\n")
        self.assertNotIn("Do not give the issue state", REQUESTS[0][1]["prompt"])

    def test_long_thread_is_digested_in_parts_then_merged(self):
        REPLY["text"] = "2026-11-01 sam: claim - done"
        note = "note\tmr\t%d\tsam\t2026-11-01T10:00\t<<<\n" + "y" * 50_000 + "\n>>>"
        long_ = Path(self.tmp.name) / "long.txt"
        long_.write_text("description\tai#1\t<<<\nthe description\n>>>\n" + "\n".join(note % n for n in range(5)) + "\n")
        code, out, err = self.run_main("thread", str(long_))
        self.assertEqual(code, 0)
        self.assertEqual(len(REQUESTS), 4)  # two notes per part: three parts, then the merge
        self.assertTrue(all("This is one part of" in body["prompt"] for _, body in REQUESTS[:3]))
        merge = REQUESTS[3][1]["prompt"]
        self.assertIn("the description", merge)
        self.assertEqual(merge.count("2026-11-01 sam: claim - done"), 3)
        self.assertNotIn("yyyy", merge)
        self.assertIn("4 calls", err)

    def test_nonempty_truncated_map_is_never_merged(self):
        REPLY["finish_reason"] = "length"
        self.addCleanup(REPLY.pop, "finish_reason")
        path = Path(self.tmp.name) / "truncated.txt"
        path.write_text("head\n" + "\n".join("note\tmr\t%d\tsam\t2026-11-01T10:00\t<<<\n%s\n>>>" %
                                                 (n, "y" * 60_000) for n in range(3)))
        code, out, _ = self.run_main("thread", str(path))
        self.assertEqual((code, out, len(REQUESTS)), (5, "", 1))

    def test_a_part_with_no_answer_ends_the_digest(self):
        REPLY["text"] = ""
        long_ = Path(self.tmp.name) / "long2.txt"
        long_.write_text("head\n" + "\n".join("note\tmr\t%d\tsam\t2026-11-01T10:00\t<<<\n%s\n>>>" % (n, "y" * 60_000) for n in range(3)))
        code, out, _ = self.run_main("thread", str(long_))
        self.assertEqual((code, out), (5, ""))

    def test_utf8_thread_reserves_space_for_instructions(self):
        path = Path(self.tmp.name) / "multilingual.txt"
        path.write_text("head\n" + "\n".join("note\tmr\t%d\t<<<\n%s\n>>>" %
                                                (n, "語" * 3000) for n in range(3)))
        with patch.object(ask, "loaded_models", return_value={ask.DEFAULT_MODEL: 8192}):
            code, _, _ = self.run_main("thread", str(path))
        self.assertEqual((code, len(REQUESTS)), (0, 4))
        self.assertEqual(sum(r["prompt"].count("語") for _, r in REQUESTS), 9000)
        self.assertTrue(all(len(r["prompt"].encode()) <= (8192 - 1200 - 1024) * 2.5 for _, r in REQUESTS))

    def test_large_single_note_can_use_remaining_context(self):
        path = Path(self.tmp.name) / "large-note.txt"
        path.write_text("head\nnote\tone\n" + "x" * 120000)
        code, _, _ = self.run_main("thread", str(path))
        self.assertEqual((code, len(REQUESTS)), (0, 2))
        self.assertIn("x" * 120000, REQUESTS[0][1]["prompt"])

    def test_note_at_context_limit_keeps_head_for_merge_only(self):
        system = f"{ask.MAP_PROMPT}\n\n{ask.RULES}"
        limit = int((65536 - 1200 - 1024) * 2.5)
        room = limit - len(ask.render_qwen(system, "", "off").encode()) - len(b"note\t\n")
        path = Path(self.tmp.name) / "limit-note.txt"
        head = "h" * ask.HEAD_CHARS
        path.write_text(head + "\nnote\t" + "x" * room)
        code, _, _ = self.run_main("thread", str(path))
        self.assertEqual((code, len(REQUESTS)), (0, 2))
        # The template strips the trailing newline charged to the packed note.
        self.assertEqual(len(REQUESTS[0][1]["prompt"].encode()), limit - 1)
        self.assertNotIn(head, REQUESTS[0][1]["prompt"])
        self.assertIn(head, REQUESTS[1][1]["prompt"])

    def test_oversize_final_note_stops_before_any_model_call(self):
        path = Path(self.tmp.name) / "oversize-note.txt"
        path.write_text("head\nnote\tone\nshort\nnote\ttwo\n" + "x" * 17000)
        with patch.object(ask, "loaded_models", return_value={ask.DEFAULT_MODEL: 8192}):
            code, _, _ = self.run_main("thread", str(path))
        self.assertEqual((code, REQUESTS), (4, []))

    def test_no_output_on_model_mismatch_or_partial_completion(self):
        for field, value, expected in (("model", "other", 3), ("finish_reason", "content_filter", 5),
                                        ("finish_reason", None, 5)):
            with patch.dict(REPLY, {field: value}):
                code, out, _ = self.run_main("thread", str(self.input))
                self.assertEqual((code, out), (expected, ""))

    def test_context_refusal_precedes_model_call(self):
        path = Path(self.tmp.name) / "too-large.txt"
        path.write_text("x" * 20000)
        for limit in (None, 8192):
            with patch.object(ask, "loaded_models", return_value={ask.DEFAULT_MODEL: limit}):
                code, _, _ = self.run_main("thread", str(path))
                self.assertEqual((code, REQUESTS), (4, []))

    def test_note_and_description_are_not_state(self):
        line = "pipeline\tai!9\t99\tsuccess\tbad"
        self.assertEqual(ask.script_facts(line), ["pipeline 99 · success · bad"])
        for text in ["description\tx\t<<<\n" + line + "\n>>>", "note\tmr\t<<<\n>>>\n" + line]:
            self.assertEqual(ask.script_facts(text), [])
        self.assertEqual(ask.script_facts("description\tx\t<<<\nbody\n>>>\n" + line),
                         ["pipeline 99 · success · bad"])

    def test_unknown_task_is_a_usage_error(self):
        code, _, _ = self.run_main("summarise", str(self.input))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
