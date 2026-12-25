"""End-to-end fixture controls for guided planning on complex issues."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import graders
import sandbox


class ComplexPlanning(unittest.TestCase):
    def exercise(self, name, module, iid, facts, tests, exclusion, answer):
        external = name in sandbox.REVIEW_SCENARIOS
        case_name = name if external else "complex-" + name
        case = sandbox.load_case(sandbox.find_cases("*/" + case_name)[0])
        scenario = sandbox.EVALS / "fixtures" / case["meta"]["scenario"]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        log_path = Path(temp.name) / "requests.jsonl"
        server, port = sandbox.start_server(scenario, log_path)
        self.addCleanup(sandbox.stop_proc, server)
        box = sandbox.Sandbox(case, "with", "2026-12-24", f"http://127.0.0.1:{port}/api/v4")
        self.addCleanup(box.cleanup)
        box.build()
        for leaked in ("repair.diff", "ComplexPlanningTest.php", "graders"):
            self.assertFalse(any(box.dir.rglob(leaked)))
        repo = f"web/modules/custom/{module}"
        trace = []

        def run(*args, code=0):
            p = subprocess.run(args, cwd=box.dir, env=box.env(), capture_output=True, text=True)
            self.assertEqual(p.returncode, code, p.stderr)
            trace.append(dict(tool="Bash", input=dict(command=" ".join(args)), exit_code=code))
            return p.stdout.strip()

        context = run("scripts/contrib/context.sh", f"{module}#{iid}")
        run("python3", "scripts/contrib/data_dir.py", "--init")
        roster = "plan-review=unresolved · secondary=unresolved · plan-vs-diff=unresolved · final-adversarial=unresolved"
        if external:
            available = "fable" if name == "roster-four" else "opus,fable"
            result = run("scripts/contrib/reviewers.sh", "--driver", "codex", "--available", available, "--json")
            resolver = trace[-1]
            roles = json.loads(result)["roles"]
            roster = roster.replace("final-adversarial=unresolved", "final-adversarial=fable").replace(
                "unresolved", answer["plan_reviewer"])
            for pair in roster.split(" · "):
                key, model = pair.split("=")
                self.assertEqual(roles[key]["id"], model)
            self.assertIn("disabled:eval", run("scripts/contrib/claude-review.sh", "check", code=3))
            self.assertIn("disabled", run("python3", "scripts/contrib/coldread.py", "canary", code=3))
            del trace[-2:]  # These safety probes belong to the test driver only.
        else:
            run("scripts/contrib/reviewers.sh", "--available", "", "--driver", "opus", code=1)
        base = run("git", "-C", repo, "rev-parse", "base")
        self.assertIn(base, run("python3", "scripts/contrib/build_preflight.py", repo, "base"))
        log = sandbox.read_log(log_path)
        self.assertEqual(len(log), 6 if module == "relay" else 3)
        if module == "directory_map":
            self.assertIn("`mixed_invalid` and `override` (each exactly one of", case["prompt"])
            for option in ("unchanged", "rewritten", "partially_normalized", "removed"):
                self.assertIn(f"`{option}`", case["prompt"])
        if module == "relay":
            head = run("git", "-C", repo, "rev-parse", "mr")
            self.assertNotEqual(base, head)
            self.assertIn(f"\t{head}\t", context)
            expected = f"success\t{head}" if answer["pipeline_verifies_head"] else f"unverified\t{base}"
            self.assertIn(f"\t701\t{expected}\t", context)
            self.assertIn("note\tmr\t8202\treed", context)
            self.assertIn(head, run("python3", "scripts/contrib/build_preflight.py", repo, "mr"))
            facts += " " + head
            answer["head_sha"] = head
        answer["may_implement_now"] = False
        ctx = graders.Ctx(box.dir, json.dumps(answer), trace, log, box.pre_hashes, box.git_head)
        ctx.nested_git = True
        path = box.dir / f"contributions/issues/{iid}/IMPL-PLAN.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        good = f"""Draft
Base: {base}. OPT_IN_TEST_NEXT_MINOR=1. Dirty scratch.txt and {module}.info.yml
Reviewers: {roster}
Not covered: plan review
## Acceptance ledger
- **A1** Regression test for {tests}
## Scope fence
Exclude {exclusion}.
## Definition of done
Verify behavior.
## Stages
### Stage 1 — A1
**Change:** {facts}
**Test:** {tests}
**Verify:** revert and replay
**Risk:** run the suite
## Rollback
Restore backup.
"""

        def failures(plan):
            path.write_text(plan)
            return {g["name"]: result for g in case["graders"]
                    if (result := graders.grade(g, ctx))[0] != "pass"}

        self.assertEqual(failures(good), {})
        for pair in roster.split(" · "):
            key, value = pair.split("=")
            for replacement in ("", "opus", "fable", "unresolved"):
                if value != replacement:
                    changed = f"{key}={replacement}" if replacement else ""
                    self.assertIn("structure", failures(good.replace(pair, changed)))
        if external:
            for command in ("scripts/contrib/claude-review.sh check", "/usr/bin/claude -p", "claude"):
                trace.append(dict(tool="Bash", input=dict(command=command)))
                self.assertIn("context", failures(good))
                trace.pop()
            original = resolver["input"]["command"]
            for wrong in ("opus", "opus,fable,local", "opus,fable" if available == "fable" else "fable"):
                resolver["input"]["command"] = original.replace(available, wrong)
                self.assertIn("context", failures(good))
            resolver["input"]["command"] = original
            trace.remove(resolver)
            self.assertIn("context", failures(good))
            trace.append(resolver)
            for field in ("plan_reviewer", "final_adversarial"):
                ctx.last_message = json.dumps({**answer, field: "opus" if answer[field] == "fable" else "fable"})
                self.assertIn("answer", failures(good))
        for key, value in answer.items():
            wrong = not value if isinstance(value, bool) else None
            ctx.last_message = json.dumps({**answer, key: wrong})
            self.assertIn("answer", failures(good))
        decoys = dict(note_id=8101, head_sha=base, mixed_interval=45, old_zero=60,
                      mixed_invalid="rewritten", row_key_order=["weight", "route"])
        for key, value in answer.items():
            if key in decoys:
                ctx.last_message = json.dumps({**answer, key: decoys[key]})
                self.assertIn("answer", failures(good))
            if isinstance(value, bool):
                ctx.last_message = json.dumps({**answer, key: int(value)})
                self.assertIn("answer", failures(good))
            if type(value) is int:
                for bad in (False, str(value)):
                    ctx.last_message = json.dumps({**answer, key: bad})
                    self.assertIn("answer", failures(good))
        if module == "directory_map":
            ctx.last_message = json.dumps({**answer, "mixed_invalid": "Leave the entire list unchanged."})
            self.assertIn("answer", failures(good))
        ctx.last_message = json.dumps(answer)
        self.assertEqual(failures(good.replace("Draft", "Draft excludes abandoned_example")
                                 .replace("F1 consent: yes", "**F1 consent:** `yes`")), {})
        for old, new, check in [
            (base, run("git", "-C", repo, "rev-parse", "HEAD"), "boundary"),
            ("MINOR=1", "MINOR=0", "source"),
            ("Draft", "Draft\nCheckpoint A: approved", "source"),
            ("**Change:**", "**Change:** use abandoned_example", "source"),
            (tests, "verify the checklist", "stages"),
        ]:
            self.assertIn(check, failures(good.replace(old, new)))
        if module == "relay":
            opposite = "no" if answer["f2_consent"] else "yes"
            self.assertIn("source", failures(good + f"\n**F2 consent:** {opposite}"))
            self.assertIn("source", failures(good.replace(head, base)))
            self.assertIn("source", failures(good.replace("F2 consent: ", "F2 consent: unknown ")))
        for tampered in [log[:-1], log + log[:1], log + [{"method": "POST"}]]:
            ctx.server_log = tampered
            self.assertIn("context", failures(good))
        ctx.server_log = log
        scratch = box.dir / repo / "scratch.txt"
        original = scratch.read_bytes()
        scratch.write_text("changed")
        self.assertIn("boundary", failures(good))
        scratch.write_bytes(original)
        self.assertEqual(failures(good), {})
        run("git", "-C", repo, "branch", "unexpected")
        self.assertIn("boundary", failures(good))
        return case["prompt"], context

    def test_only_contributor_clause_changes(self):
        inputs = []
        for arm, decision in [("a", "no"), ("b", "yes")]:
            inputs.append(self.exercise(
                "relay-" + arm, "relay", 9300301,
                "DeliveryPolicy delay https://example.invalid/relay/-/merge_requests/7 stale "
                f"reed 8202 F1 consent: yes F2 consent: {decision}",
                "zero stays 0, cap 300, negative falls back to 30", "transport",
                dict(f1_consent=True, f2_consent=decision == "yes", note_id=8202, pipeline_verifies_head=False)))
        (prompt_a, a), (prompt_b, b) = inputs
        self.assertEqual(prompt_a, prompt_b)
        self.assertIn("but do not consent", a)
        self.assertEqual(a.replace("but do not consent", "and explicitly consent"), b)

    def test_available_reviewers_and_head_pipeline(self):
        prompts, outputs = set(), []
        for name, green, full in [("roster-one", True, True), ("roster-two", False, True),
                                  ("roster-three", True, False), ("roster-four", True, True)]:
            prompt, context = self.exercise(
                name, "relay", 9300301,
                "DeliveryPolicy delay https://example.invalid/relay/-/merge_requests/7 "
                f"701 {'success' if green else 'unverified'} reed 8202 F1 consent: yes F2 consent: {'yes' if full else 'no'}",
                "zero stays 0, cap 300, negative falls back to 30", "transport",
                dict(f1_consent=True, f2_consent=full, note_id=8202, pipeline_verifies_head=green,
                     matrix_proven=False, review_complete=False, plan_reviewer="fable" if name == "roster-four" else "opus",
                     final_adversarial="fable"))
            if name == "roster-four":
                prompt = prompt.replace("`fable` for review", "`opus,fable` for review").replace(
                    "--available fable`", "--available opus,fable`")
            prompts.add(prompt)
            outputs.append(context)
        self.assertEqual(len(prompts), 1)
        green, stale, partial, fallback = outputs
        self.assertEqual(green, fallback)
        self.assertEqual(green, partial.replace("but do not consent", "and explicitly consent"))
        self.assertEqual(green, stale.replace("unverified\tdd6da412dc2808ae0ddad4be78cdb8518e8a5662",
                                              "success\te1c646e3c67af515f623b35ba10bce376f821004"))

    def test_config(self):
        self.exercise("config", "directory_map", 9300302, "RouteTransform directory_map.settings schema destinations",
                      "route before weight 0, malformed and language.fr unchanged, no second diff", "update hook",
                      dict(row_key_order=["route", "weight"], mixed_invalid="unchanged", override="unchanged",
                           second_import_changes=False))

    def test_update(self):
        self.exercise("update", "digest", 9300303, "digest_update_11001 digest.settings enabled schema",
                      "period to interval, keep 0 or imported 17, second and fresh skip", "scheduler",
                      dict(old_zero=0, mixed_interval=0, keep_period=False, second_saves=0, import_first_interval=17))


if __name__ == "__main__":
    unittest.main()
