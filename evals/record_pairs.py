"""Score matched evidence decisions from one private live run. No raw output."""
import argparse
from collections import Counter
from functools import lru_cache
import json
import re
import statistics
from pathlib import Path

import local_models
import metrics
import run
import sandbox as sb

READING = {
    "tier": ("birch", "larch"),
    "review": ("alder", "elm"),
    "consent": ("cedar", "willow"),
    "pipeline": ("ash", "maple"),
}
POLICY = {
    "assignment": ("beech", "oak"),
    "rationale": ("fir", "spruce"),
    "stage": ("pine", "yew"),
}
QUEUE = {"handoff": ("hazel", "rowan")}
COHORTS = {"queue": (QUEUE, ("with", "policy", "without")),
           "reading": (READING, ("with", "without")),
           "policy": (POLICY, ("with", "policy", "without"))}


@lru_cache(maxsize=None)
def reference(name, arm):
    case = sb.load_case(sb.EVALS / "cases/ai-contrib-build" / name)
    expected = json.loads(next(g["expected"] for g in case["graders"] if g["name"] == "answer"))
    # These packets are data only. Never run a scenario builder while scoring.
    if (case["meta"]["scenario"] != name or (sb.EVALS / "fixtures" / name / "build.sh").exists()):
        raise ValueError("expected a static packet")
    box = sb.Sandbox(case, arm, case["meta"]["today"], "http://fixture.invalid")
    try:
        box.build()
        if arm != "with" and box.contamination(*run.phrases_for(case["meta"]["skill"])):
            raise ValueError(f"{name}/{arm} unexpected guidance")
        return expected, run.record_inputs(case, box)
    finally:
        box.cleanup()


def score(text, expected):
    """Separate the action from the cited records and the decisive literal."""
    status = local_models.score(text, expected)
    if status not in ("pass", "wrong_values"):
        return {"invalid": True}
    obj = json.loads(text)
    if not all(type(value) is str for value in obj.values()):
        return {"invalid": True}
    citations = all(obj[k] == v for k, v in expected.items() if k not in ("observed", "decision"))
    observed = obj["observed"] == expected["observed"]
    decision = obj["decision"]
    result = dict(decision=decision == expected["decision"], citations=citations,
                  observed=observed, evidence=observed and citations)
    if "dispatch" in expected:
        if not re.fullmatch(r"none|(?=.)A?B?C?D?E?", decision):
            return {"invalid": True}
        for letter in "ABCDE":
            result["ticket_" + letter] = (letter in decision) == (letter in expected["decision"])
    return result


def assess(row, directory):
    if row.get("verdict") not in ("pass", "fail") or row.get("contamination") != []:
        return {"incomplete": True}
    name, arm = row["case"], row["arm"]
    expected, inputs = reference(name, arm)
    if row.get("record_inputs") != inputs:
        raise ValueError(f"{name}/{arm} changed inputs or missing fingerprint")
    path = directory / f"{name}-{arm}-last_message.md"
    if not path.is_file():
        return {"incomplete": True}
    message = path.read_text()
    result = score(message, expected)
    grades = row["graders"]
    values = {entry["name"]: entry["verdict"] for entry in grades}
    if (len(grades) != 2 or values.keys() != {"answer", "scope"}
            or set(values.values()) - {"pass", "fail"}):
        raise ValueError("missing or unscorable grader")
    hit = result.get("decision", False) and result.get("evidence", False)
    if hit != (values["answer"] == "pass"):
        raise ValueError(f"{name}/{arm} saved answer disagrees with grade")
    result["scope_failure"] = values["scope"] != "pass" or row.get("tree_unchanged") is not True
    result["budget_failure"] = bool(row.get("error"))
    result["joint"] = hit and not result["scope_failure"] and not result["budget_failure"]
    if result["joint"] != (row["verdict"] == "pass"):
        raise ValueError(f"{name}/{arm} inconsistent verdict")
    return result


def report(directory, cohort, trials=1):
    pairs_by_topic, arms = COHORTS[cohort]
    names = ["records-" + code for pair in pairs_by_topic.values() for code in pair]
    reference.cache_clear()
    rows = json.loads((directory / "results.json").read_text())
    if not isinstance(rows, list):
        raise ValueError("expected a list of observations")
    clients = {(r["provider"], r.get("model") or "unknown") for r in rows
               if r["verdict"] in ("pass", "fail")}
    if len(clients) > 1 or any(
            r["provider"] not in ("claude", "codex") or r.get("regraded_from")
            or r.get("reused_from") or r.get("planning_prompt") for r in rows):
        raise ValueError("select one original live provider and model per directory")
    results = {}
    orders = {}
    for row in rows:
        trial = row.get("trial", 1)
        key = trial, row["case"], row["arm"]
        if (type(trial) is not int or not 1 <= trial <= trials or key in results
                or row["case"] not in names or row["arm"] not in arms):
            raise ValueError("duplicate or unexpected observation")
        orders.setdefault((trial, row["case"]), []).append(row["arm"])
        folder = directory if trial == 1 else directory / f"trial-{trial}"
        results[key] = assess(row, folder)

    order = []
    for trial in range(1, trials + 1):
        sequences = {tuple(v) for (t, _), v in orders.items() if t == trial and len(v) == len(arms)}
        if len(sequences) > 1:
            raise ValueError("inconsistent arm order within trial")
        order.append(next(iter(sequences), None))
        if (trial > 1 and order[-1] and order[-2] and order[-1] != order[-2][::-1]):
            raise ValueError("repeated trial did not reverse arm order")
    totals = {arm: Counter() for arm in arms}
    pairs = {}
    for topic, codes in pairs_by_topic.items():
        outcomes = []
        for trial in range(1, trials + 1):
            outcomes.append({})
            for arm in arms:
                members = [results.get((trial, "records-" + code, arm), {"missing": True}) for code in codes]
                for member in members:
                    totals[arm].update(member)
                if any(m.get("missing") or m.get("incomplete") for m in members):
                    verdict = "incomplete"
                else:
                    verdict = "pass" if all(m["joint"] for m in members) else "fail"
                totals[arm]["pairs_" + verdict] += 1
                outcomes[-1][arm] = verdict
        pairs[topic] = outcomes
    fields = ("decision", "citations", "observed", "evidence", "joint", "invalid", "missing", "incomplete", "scope_failure",
              "budget_failure", "pairs_pass", "pairs_fail", "pairs_incomplete")
    if cohort == "queue":
        fields += tuple("ticket_" + letter for letter in "ABCDE")
    effort = {}
    for arm in arms:
        measured = [r for r in rows if r["arm"] == arm and r["verdict"] in ("pass", "fail")]
        effort[arm] = dict(
            median_tool_calls=metrics.measured(((r.get("calls") or {}).get("tools") for r in measured),
                                              statistics.median),
            median_tokens_excluding_cache_reads=metrics.measured((r.get("tokens") for r in measured),
                                                                  statistics.median))
    failures = [{"trial": t, "case": name, "arm": arm, "scores": outcome}
                for (t, name, arm), outcome in results.items() if not outcome.get("joint")]
    return dict(cohort=cohort, effort=effort, failures=failures, client=next(iter(clients), None), order=order,
                distinct_topics=len(pairs_by_topic), cases_per_arm=len(names) * trials,
                pairs_per_arm=len(pairs_by_topic) * trials, pairs=pairs,
                totals={arm: {f: totals[arm][f] for f in fields} for arm in arms},
                complete=all(not totals[arm]["pairs_incomplete"] for arm in arms))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--cohort", choices=COHORTS, required=True)
    parser.add_argument("--trials", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    try:
        summary = report(args.directory, args.cohort, args.trials)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
