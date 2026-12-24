#!/usr/bin/env python3
"""Paired, synthetic Drupal API reviews. Send serial requests to one selected local model."""
import argparse
from collections import Counter
import http.client
import json
import random
import statistics
import subprocess
import time

import local_models

# Each pair uses the exact same contract and counterexample. The prompt includes
# one implementation only. The oracle is checked separately against Drupal core.
PAIRS = {
    "form": (
        "The form value 'count' is integer 0. Return the count or 10 if the field is absent.",
        "$form = (new \\Drupal\\Core\\Form\\FormState())->setValue('count', 0);",
        "$form->getValue('count', 10)", "$form->getValue('count') ?: 10", 0, 10),
    "cache": (
        "Combine max-ages of permanent (-1) and 60 seconds using Drupal cache semantics.",
        "$ttl = -1; $limit = 60;",
        "\\Drupal\\Core\\Cache\\Cache::mergeMaxAges($ttl, $limit)", "min($ttl, $limit)", 60, -1),
    "settings": (
        "Count an explicitly stored NULL as present. The settings contain ['pane' => ['label' => NULL]].",
        "$settings = ['pane' => ['label' => NULL]];",
        "\\Drupal\\Component\\Utility\\NestedArray::keyExists($settings, ['pane', 'label'])",
        "isset($settings['pane']['label'])", True, False),
    "tags": (
        "Preserve both unique cache tags from the two lists in first-seen order.",
        "$first = ['node:1']; $second = ['node:2'];",
        "\\Drupal\\Core\\Cache\\Cache::mergeTags($first, $second)", "$first + $second",
        ["node:1", "node:2"], ["node:1"]),
}


def samples():
    for key, (task, setup, clean, broken, wanted, actual) in PAIRS.items():
        for defect, expr, value in [(False, clean, wanted), (True, broken, actual)]:
            code = setup + "\nreturn " + expr + ";"
            yield key, task, code, {"defect": defect, "actual": value, "expected": wanted}


def verify():
    # Execute only literal, version-controlled examples. No model response is executed.
    program = "<?php\nrequire 'vendor/autoload.php';\n"
    for key, _, code, gold in samples():
        program += "$v = (static function () {\n" + code + "\n})();\n"
        program += 'echo json_encode($v, JSON_THROW_ON_ERROR), PHP_EOL;\n'
    proc = subprocess.run(["ddev", "exec", "php"], input=program, text=True,
                          capture_output=True, check=True, timeout=60)
    values = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(values) != 2 * len(PAIRS):
        raise ValueError("wrong number of Drupal results")
    for value, (key, _, _, gold) in zip(values, samples()):
        if not local_models.matches(json.dumps(dict(gold, actual=value)), gold):
            raise ValueError("unexpected Drupal result for " + key)
    print("Drupal verified all %d snippets" % len(values))


def trial(model, task, code, gold):
    prompt = ("Review this Drupal 11 PHP function body. Return one JSON object only with defect "
              "(boolean, does the code violate the requirement?), actual (the return value for the "
              "given input), expected (the required return value). Preserve JSON types. No Markdown.\n"
              "Requirement: " + task + "\nPHP:\n" + code)
    options = dict(model=model, temperature=0.2, max_tokens=768,
                   messages=[dict(role="user", content=prompt)])
    conn = http.client.HTTPConnection("127.0.0.1", 1234, timeout=120)
    start = time.monotonic()
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(options), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("LM Studio HTTP %d" % response.status)
        data = json.loads(response.read())
    finally:
        conn.close()
    if data.get("model") != model:
        raise RuntimeError("unexpected served model")
    item = data["choices"][0]
    answer = item["message"].get("content")
    status = local_models.score(answer, gold) if item.get("finish_reason") == "stop" else "incomplete"
    if status == "wrong_values":
        if json.loads(answer)["defect"] is (not gold["defect"]):
            status = "miss" if gold["defect"] else "false_positive"
    return status, round(time.monotonic() - start, 3)


def summary(rows):
    """A pair passes only if the clean and defective versions both pass."""
    # Repeats of a snippet measure consistency, not extra distinct examples.
    pairs = {}
    for r in rows:
        key = (r["case"], r["repeat"])
        variants = pairs.setdefault(key, {})
        if r["defect"] in variants:
            raise ValueError("duplicate pair member")
        variants[r["defect"]] = r["status"]
    if not pairs or any(set(pair) != {False, True} for pair in pairs.values()):
        raise ValueError("incomplete comparison")
    both = {k: set(pair.values()) == {"pass"} for k, pair in pairs.items()}
    cases = sorted({case for case, trial in both})
    return dict(distinct_pairs=len(cases), repeated_pairs=len(pairs),
                paired_passes=sum(both.values()),
                always_passed=[c for c in cases if all(ok for (case, _), ok in both.items() if c == case)],
                clean=dict(Counter(r["status"] for r in rows if not r["defect"])),
                defective=dict(Counter(r["status"] for r in rows if r["defect"])),
                median=statistics.median(r["seconds"] for r in rows),
                p95=statistics.quantiles([r["seconds"] for r in rows], n=100, method="inclusive")[94])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify-drupal", action="store_true")
    mode.add_argument("--model")
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=5)
    parser.add_argument("--expect-context", type=int, help="require this loaded context length")
    parser.add_argument("--require-perfect", action="store_true", help="exit nonzero on any failed pair")
    args = parser.parse_args()
    if args.verify_drupal:
        verify()
        return
    loaded = json.loads(subprocess.check_output(["lms", "ps", "--json"], text=True, timeout=15))
    model = next((m for m in loaded if m["identifier"] == args.model), None)
    if not model:
        parser.error("choose a loaded LM Studio identifier")
    if args.expect_context is not None and args.expect_context != model.get("contextLength"):
        parser.error("loaded context does not match --expect-context")
    runs = []
    for i in range(args.repeat):
        cases = list(samples())
        random.Random(i).shuffle(cases)
        for key, task, code, gold in cases:
            status, seconds = trial(args.model, task, code, gold)
            row = dict(model=model["modelKey"], context=model["contextLength"], case=key,
                       defect=gold["defect"], repeat=i+1, status=status, seconds=seconds)
            runs.append(row)
            print(json.dumps(row), flush=True)
    result = summary(runs)
    print(json.dumps(result))
    if args.require_perfect and result["paired_passes"] != result["repeated_pairs"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
