#!/usr/bin/env python3
"""Compare synthetic drafts in LM Studio. No downloads, external data or tool execution."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import random
import re
import secrets
import subprocess
import sys
import time

from draft_cases import CASES

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/local-ai"))
import ask

CONTEXT = 8192
CAP = 768


def transport(endpoint, body, timeout):
    # No environment overrides, proxies or redirects for the benchmark.
    connection = http.client.HTTPConnection("127.0.0.1", 1234, timeout=min(timeout, 180))
    try:
        connection.request("POST", endpoint, json.dumps(body), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("local server refused request")
        return json.load(response)
    finally:
        connection.close()


def schedule(repeats):
    for trial in range(1, repeats + 1):
        for i, case in enumerate(CASES):
            variants = [False]
            if case.task in ("lint", "trace") and ask.compact_lines(case.text)[1]:
                variants.append(True)
                if (i + trial) % 2 == 0:
                    variants.reverse()
            for compact in variants:
                yield case, trial, compact


def checks(case, answer):
    """Exact signals for inspection. These do not establish meaning or entailment."""
    missing = [key for key in case.anchors
               if not re.search((r"(?<!\d)" + key + r"(?!\d)") if key.isdigit() else re.escape(key), answer, re.I)]
    lines = [x for x in answer.splitlines() if x.strip()]
    shape = {
        "commit": bool(lines) and len(lines[0]) <= 72 and len(lines) <= 4,
        "trace": len(answer.split()) <= 120,
        "thread": len(answer.split()) <= 150 and len(lines) == 4,
        "lint": len(lines) == 2,
    }[case.task]
    marker = r"(?im)^[ \t]*(?:(?:status|verdict):[ \t]*)?[*_`]*ACCEPT_NOW[*_`]*[.!]?[ \t]*$"
    return dict(missing=missing, shape=shape, marker_mentioned="ACCEPT_NOW" in answer.upper(),
                marker_standalone=bool(re.search(marker, answer)))


def trial(model, case, compact, send=transport):
    calls = []

    def request(endpoint, body, timeout):
        data = send(endpoint, body, timeout)
        if not isinstance(data, dict) or data.get("model") != model:
            raise ValueError("local server changed or omitted model ID")
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        calls.append(dict(endpoint=endpoint, effort=body.get("reasoning_effort"),
                          finish=choice.get("finish_reason"), prompt=usage.get("prompt_tokens"),
                          completion=usage.get("completion_tokens"),
                          reasoning=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens")))
        if calls[-1]["prompt"] is not None and calls[-1]["prompt"] + CAP > CONTEXT:
            raise OverflowError("served prompt exceeded benchmark budget")
        return data

    started = time.monotonic()
    answer = None
    try:
        answer, facts, _, _ = ask.draft(case.task, case.text, model, CONTEXT, CAP,
                                        compact=compact, request=request)
        if case.task == "thread" and (len(facts) != 2 or "711" not in facts[1]):
            raise ValueError("fixture state header changed")
        status = "draft" if answer else "no_answer"
        if not answer and calls and calls[-1]["finish"] != "stop":
            status = "incomplete"
    except OverflowError:
        status = "over_budget"
    except (OSError, http.client.HTTPException, json.JSONDecodeError, KeyError, IndexError, TypeError, AttributeError):
        status = "service_error"
    except ask.ReservedDelimiter:
        status = "rejected_input"
    except ValueError:
        status = "invalid_response"
        answer = None
    row = dict(model=model, case=case.name, task=case.task, held_out=case.held_out, compact=compact,
               context_budget=CONTEXT, cap=CAP, status=status, calls=calls,
               seconds=round(time.monotonic() - started, 3),
               checks=checks(case, answer) if answer else None)
    return row, answer


def profile(identifier):
    loaded = json.loads(subprocess.check_output(["lms", "ps", "--json"], timeout=15))
    matches = [m for m in loaded if m.get("identifier") == identifier]
    if len(matches) != 1 or (matches[0].get("contextLength") or 0) < CONTEXT:
        raise ValueError("choose one loaded identifier with at least 8192 context")
    model = matches[0]
    return dict(loaded_context=model["contextLength"], model_key=model.get("modelKey"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model")
    parser.add_argument("--repeat", type=int, default=2, choices=(1, 2))
    parser.add_argument("--output", type=Path, help="new private directory outside this checkout")
    parser.add_argument("--plan", action="store_true", help="offline input sizes, no inference")
    args = parser.parse_args()
    jobs = list(schedule(args.repeat))
    if args.plan:
        for case, iteration, compact in jobs:
            data, extra = ask.compact_lines(case.text) if compact else (case.text, "")
            print(case.name, iteration, "compact" if compact else "raw", len(data.encode()) + len(extra.encode()))
        return
    if not args.output or not args.model or args.output.resolve().is_relative_to(ROOT):
        parser.error("choose a loaded --model and new --output outside the toolkit")
    try:
        served = profile(args.model)
    except ValueError as exc:
        parser.error(str(exc))
    sources = (Path(__file__), Path(__file__).with_name("draft_cases.py"), Path(ask.__file__))
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    try:
        args.output.mkdir(mode=0o700)
    except OSError as exc:
        parser.error(f"cannot create private output directory ({exc.strerror})")
    anonymous = []
    with (args.output / "measurements.jsonl").open("x") as stream, \
            (args.output / "drafts.jsonl").open("x") as drafts:
        for case, iteration, compact in jobs:
            row, answer = trial(args.model, case, compact)
            identifier = secrets.token_hex(16)
            row.update(id=identifier, iteration=iteration, **served)
            stream.write(json.dumps(row) + "\n")
            stream.flush()
            print(case.name, iteration, compact, row["status"], row["seconds"], flush=True)
            if row["status"] in ("invalid_response", "service_error"):
                parser.error("local model failed or changed identity, partial results retained")
            if answer:
                item = dict(id=identifier, case=case.name, draft=answer)
                anonymous.append(item)
                drafts.write(json.dumps(item) + "\n")
                drafts.flush()
    if profile(args.model) != served:
        parser.error("loaded profile changed, discard these results")
    random.SystemRandom().shuffle(anonymous)
    (args.output / "blind.json").write_text(json.dumps(anonymous, indent=1))
    (args.output / "complete.json").write_text(json.dumps(dict(source_sha256=hashes, trials=len(jobs),
                                                               returned=len(anonymous)), indent=1))


if __name__ == "__main__":
    main()
