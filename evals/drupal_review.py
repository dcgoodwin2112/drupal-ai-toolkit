#!/usr/bin/env python3
"""Paired, synthetic Drupal API reviews. Send serial requests to one selected local model."""
import argparse
from collections import Counter
import hashlib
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


# A separate cohort so the original prompts and their seeded order stay stable.
# Keep both variants plausible. Neither the presence of a Drupal call nor the
# length of an expression should suffice to identify a defect.
EXTENDED = {
    "access_neutral": (
        "Return whether an unmet condition made this result neutral. It must not deny access outright.",
        r"$result = \Drupal\Core\Access\AccessResult::allowedIf(FALSE);",
        "$result->isNeutral()", "$result->isForbidden()", True, False),
    "access_veto": (
        "Return whether the combined Drupal access result allows access. A forbidden result vetoes an allow.",
        r"$a = \Drupal\Core\Access\AccessResult::allowed();" "\n"
        r"$b = \Drupal\Core\Access\AccessResult::forbidden();",
        "$a->orIf($b)->isAllowed()", "$a->isAllowed() || $b->isAllowed()", False, True),
    "metadata": (
        "Return the original max-age of the parent after computing the merged metadata for a child.",
        r"$parent = (new \Drupal\Core\Cache\CacheableMetadata())->setCacheMaxAge(120);" "\n"
        r"$child = (new \Drupal\Core\Cache\CacheableMetadata())->setCacheMaxAge(0);" "\n"
        "$combined = $parent->merge($child);",
        "$parent->getCacheMaxAge()", "$combined->getCacheMaxAge()", 120, 0),
    "render_order": (
        "Return only render child keys in ascending weight order, keeping insertion order for ties.",
        "$build = ['#type' => 'container', 'z' => ['#weight' => 2], 'b' => [], 'a' => []];",
        r"\Drupal\Core\Render\Element::children($build, TRUE)",
        r"\Drupal\Core\Render\Element::children($build)", ["b", "a", "z"], ["z", "b", "a"]),
    "numeric_keys": (
        "Merge two lists of attached libraries. Keep both libraries in source order even at the same index.",
        "$lists = [[0 => 'core/drupal'], [0 => 'core/once']];",
        r"\Drupal\Component\Utility\NestedArray::mergeDeepArray($lists)",
        r"\Drupal\Component\Utility\NestedArray::mergeDeepArray($lists, TRUE)",
        ["core/drupal", "core/once"], ["core/once"]),
    "form_null": (
        "Return the submitted nested value including explicit NULL. Use 'auto' only if the key is absent.",
        r"$form = (new \Drupal\Core\Form\FormState())->setValue(['pane', 'mode'], NULL);",
        "$form->getValue(['pane', 'mode'], 'auto')", "$form->getValue(['pane', 'mode']) ?? 'auto'",
        None, "auto"),
    "query_flag": (
        "Return a query string with an unvalued preview flag and a readable path with literal slashes.",
        "$query = ['preview' => NULL, 'path' => 'node/7'];",
        r"\Drupal\Component\Utility\UrlHelper::buildQuery($query)", "http_build_query($query)",
        "preview&path=node/7", "path=node%2F7"),
    "replace_tags": (
        "Replace the entire default cache tag list with the override. Obsolete tags must be dropped.",
        "$defaults = ['tags' => ['node:1']]; $override = ['tags' => ['node:2']];",
        "array_replace($defaults, $override)['tags']",
        r"\Drupal\Component\Utility\NestedArray::mergeDeep($defaults, $override)['tags']",
        ["node:2"], ["node:1", "node:2"]),
}
SUITES = {"baseline": PAIRS, "extended": EXTENDED}


def samples(suite="baseline"):
    for key, (task, setup, clean, broken, wanted, actual) in SUITES[suite].items():
        if local_models.matches(json.dumps({"value": actual}), {"value": wanted}):
            raise ValueError("indistinguishable pair " + key)
        for defect, expr, value in [(False, clean, wanted), (True, broken, actual)]:
            code = setup + "\nreturn " + expr + ";"
            yield key, task, code, {"defect": defect, "actual": value, "expected": wanted}


def ordered_samples(suite, seed):
    cases = list(samples(suite))
    random.Random(seed).shuffle(cases)
    return cases


def prompt_for(task, code):
    return ("Review this Drupal 11 PHP function body. Return one JSON object only with defect "
              "(boolean, does the code violate the requirement?), actual (the return value for the "
              "given input), expected (the required return value). Preserve JSON types. No Markdown.\n"
              "Requirement: " + task + "\nPHP:\n" + code)


def fingerprint(suite):
    cases = [(key, prompt_for(task, code), gold) for key, task, code, gold in samples(suite)]
    return hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()


def verify(suite="baseline"):
    # Execute only literal, version-controlled examples. No model response is executed.
    program = "<?php\nrequire 'vendor/autoload.php';\necho Drupal::VERSION, PHP_EOL;\n"
    for _, _, code, _ in samples(suite):
        program += "$v = (static function () {\n" + code + "\n})();\n"
        program += 'if (is_object($v)) { throw new LogicException("Return an observable value"); }\n'
        program += 'echo json_encode($v, JSON_THROW_ON_ERROR), PHP_EOL;\n'
    proc = subprocess.run(["ddev", "exec", "php"], input=program, text=True,
                          capture_output=True, check=True, timeout=60)
    version, *lines = proc.stdout.splitlines()
    if not version.startswith("11."):
        raise ValueError("expected Drupal 11")
    if len(lines) != 2 * len(SUITES[suite]):
        raise ValueError("wrong number of Drupal results")
    for line, (key, _, _, gold) in zip(lines, samples(suite)):
        if not local_models.matches(json.dumps(dict(gold, actual=json.loads(line))), gold):
            raise ValueError("unexpected Drupal result for " + key)
    print(json.dumps(dict(drupal=version, suite=suite, verified=len(lines), fingerprint=fingerprint(suite))))


def trial(model, task, code, gold):
    prompt = prompt_for(task, code)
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
    if len({(r.get("suite"), r.get("fingerprint"), r.get("model"), r.get("context"),
             r.get("planned_repeats")) for r in rows}) != 1:
        raise ValueError("expected one suite and model profile")
    suite = rows[0].get("suite")
    if suite is not None and (suite not in SUITES or rows[0].get("fingerprint") != fingerprint(suite)):
        raise ValueError("unexpected suite fingerprint")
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
    if suite is not None:
        count = rows[0].get("planned_repeats")
        if type(count) is not int or not 1 <= count <= 10:
            raise ValueError("invalid planned repeat count")
        expected = {(key, n) for key in SUITES[suite] for n in range(1, count + 1)}
        if set(pairs) != expected:
            raise ValueError("missing or unexpected case or repeat")
    by_case = {}
    for case in cases:
        members = [pair for (name, _), pair in pairs.items() if name == case]
        by_case[case] = dict(trials=len(members),
                             passed=sum(set(pair.values()) == {"pass"} for pair in members),
                             clean=dict(Counter(pair[False] for pair in members)),
                             defective=dict(Counter(pair[True] for pair in members)))
    return dict(by_case=by_case, distinct_pairs=len(cases), repeated_pairs=len(pairs),
                paired_passes=sum(both.values()),
                always_passed=[c for c in cases if all(ok for (case, _), ok in both.items() if c == case)],
                clean=dict(Counter(r["status"] for r in rows if not r["defect"])),
                defective=dict(Counter(r["status"] for r in rows if r["defect"])),
                median=statistics.median(r["seconds"] for r in rows),
                p95=statistics.quantiles([r["seconds"] for r in rows], n=100, method="inclusive")[94])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=SUITES, default="baseline")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify-drupal", action="store_true")
    mode.add_argument("--model")
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=5)
    parser.add_argument("--expect-fingerprint", help="require the suite digest from --verify-drupal")
    parser.add_argument("--expect-context", type=int, help="require this loaded context length")
    parser.add_argument("--require-perfect", action="store_true", help="exit nonzero on any failed pair")
    args = parser.parse_args()
    digest = fingerprint(args.suite)
    if args.expect_fingerprint is not None and args.expect_fingerprint != digest:
        parser.error("suite differs from --expect-fingerprint")
    if args.verify_drupal:
        verify(args.suite)
        return
    loaded = json.loads(subprocess.check_output(["lms", "ps", "--json"], text=True, timeout=15))
    model = next((m for m in loaded if m["identifier"] == args.model), None)
    if not model:
        parser.error("choose a loaded LM Studio identifier")
    if args.expect_context is not None and args.expect_context != model.get("contextLength"):
        parser.error("loaded context does not match --expect-context")
    runs = []
    for i in range(args.repeat):
        for key, task, code, gold in ordered_samples(args.suite, i):
            status, seconds = trial(args.model, task, code, gold)
            row = dict(suite=args.suite, fingerprint=digest, model=model["modelKey"], context=model["contextLength"], case=key,
                       defect=gold["defect"], repeat=i+1, planned_repeats=args.repeat, status=status, seconds=seconds)
            runs.append(row)
            print(json.dumps(row), flush=True)
    result = summary(runs)
    result.update(suite=args.suite, fingerprint=digest, planned_repeats=args.repeat)
    print(json.dumps(result))
    if args.require_perfect and result["paired_passes"] != result["repeated_pairs"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
