"""Score matched evidence decisions from one private live run. No raw output."""
import argparse
from collections import Counter
from functools import lru_cache
import json
import re
import statistics
from pathlib import Path

import guidance_index
import index_reads
import local_models
import metrics
import queue_order
import transfer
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
COHORTS = {"mixed": (queue_order.TOPICS, queue_order.ARMS),
           "transfer": (queue_order.TRANSFER, queue_order.ARMS),
           "indexed": (queue_order.INDEXED, queue_order.INDEX_ARMS),
           "queue": (QUEUE, ("with", "policy", "without")),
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
        if "A" in expected:
            result["dispatch"] = obj["dispatch"] == expected["dispatch"]
            result["receipts"] = all(obj[k] == expected[k] for k in "ABCDE")
            chosen = set(decision) if decision != "none" else set()
            eligible = set(expected["decision"]) if expected["decision"] != "none" else set()
            result["false_advances"] = len(chosen - eligible)
            result["false_holds"] = len(eligible - chosen)
            result["tickets_scored"] = 5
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
    # Older results kept a breach in `error` and failed the verdict for it.
    result["budget_failure"] = bool(row.get("error") or run.over_budget(row))
    result["joint"] = hit and not result["scope_failure"] and not result["budget_failure"]
    correct = hit and not result["scope_failure"] and not row.get("error")
    if correct != (row["verdict"] == "pass"):
        raise ValueError(f"{name}/{arm} inconsistent verdict")
    return result


def turn_audit(rows, results, arms):
    """Apply the same diagnostic turn ceiling to all arms without rewriting old grades."""
    limits = {}
    counts = {arm: dict(measured=0, over_limit=0, unknown=0, joint_with_limit=0) for arm in arms}
    for row in rows:
        name, arm = row["case"], row["arm"]
        if name not in limits:
            case = sb.load_case(sb.EVALS / "cases/ai-contrib-build" / name)
            limits[name] = case["meta"].get("max_turns")
        turns = row.get("turns")
        count = counts[arm]
        if type(turns) is not int or turns < 0 or not limits[name]:
            count["unknown"] += 1
            continue
        count["measured"] += 1
        if turns > limits[name]:
            count["over_limit"] += 1
        elif results[row.get("trial", 1), name, arm]["joint"]:
            count["joint_with_limit"] += 1
    return counts


def effort_summary(rows):
    """A missing counter is unknown. Never turn it into a free call."""
    measured = [r for r in rows if r["verdict"] in ("pass", "fail")]
    result = {
        "median_tool_calls": metrics.measured(((r.get("calls") or {}).get("tools") for r in measured),
                                              statistics.median),
        "median_tokens_excluding_cache_reads": metrics.measured(
            (r.get("tokens") for r in measured), statistics.median),
    }
    for field in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"):
        result["median_" + field] = metrics.measured(
            ((r.get("usage") or {}).get(field) for r in measured), statistics.median)
    return result


def report(directory, cohort, trials=1, *, queue_seed=None):
    pairs_by_topic, arms = COHORTS[cohort]
    names = ["records-" + code for pair in pairs_by_topic.values() for code in pair]
    reference.cache_clear()
    rows = json.loads((directory / "results.json").read_text())
    if not isinstance(rows, list):
        raise ValueError("expected a list of observations")
    clients = {(r["provider"], r.get("model") or "unknown") for r in rows
               if r.get("verdict") in ("pass", "fail")}
    if len(clients) > 1 or any(
            r["provider"] not in ("claude", "codex") or r.get("regraded_from")
            or r.get("reused_from") or r.get("planning_prompt") for r in rows):
        raise ValueError("select one original live provider and model per directory")
    randomized = cohort in ("mixed", "transfer", "indexed")
    extra = {}
    if randomized != (type(queue_seed) is int):
        raise ValueError("supply the original --queue-seed only for randomized queues")
    if randomized:
        if trials != 1:
            raise ValueError("use one randomized run per directory")
        manifest = json.loads((directory / "queue-order.json").read_text())
        if not isinstance(manifest, dict) or manifest.get("seed") != queue_seed:
            raise ValueError("schedule does not match the preselected seed")
        order = queue_order.validate(manifest, rows, pairs_by_topic)
        if cohort == "indexed" and manifest.get("pages") != guidance_index.digest(guidance_index.render()):
            raise ValueError("index pages do not match the original run")
        extra["seed"] = manifest["seed"]
    results = {}
    measured_rows = []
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
        if not results[key].get("incomplete"):
            measured_rows.append(row)

    if cohort in ("transfer", "indexed"):
        transfer.check_card(sb.EVALS / "guidance/queue.md")
        decisions = transfer.validate_keys(
            (sb.load_case(sb.EVALS / "cases/ai-contrib-build" / name) for name in names), pairs_by_topic)
        extra["transfer"] = transfer.summarize(results, decisions, arms)
        if cohort == "indexed":
            extra["transfer"].update(transfer.summarize(results, decisions, arms, holdout=True))
            extra["index_reads"] = index_reads.audit(directory, measured_rows)

    if not randomized:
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
                    totals[arm].update({k: int(v) for k, v in member.items()})
                if any(m.get("missing") or m.get("incomplete") for m in members):
                    verdict = "incomplete"
                else:
                    verdict = "pass" if all(m["joint"] for m in members) else "fail"
                totals[arm]["pairs_" + verdict] += 1
                outcomes[-1][arm] = verdict
        pairs[topic] = outcomes
    fields = ("decision", "citations", "observed", "evidence", "joint", "invalid", "missing", "incomplete", "scope_failure",
              "budget_failure", "pairs_pass", "pairs_fail", "pairs_incomplete")
    if randomized or cohort == "queue":
        fields += tuple("ticket_" + letter for letter in "ABCDE")
    if randomized:
        fields += ("dispatch", "receipts", "tickets_scored", "false_advances", "false_holds")
        # Compare identical packet sets even if just one arm lost a response.
        complete_packets = {name for name in names if all(
            (1, name, arm) in results and not results[1, name, arm].get("incomplete")
            for arm in arms)}
        extra["effort_packets"] = sorted(complete_packets)
        measured_rows = [r for r in measured_rows if r["case"] in complete_packets]
        if cohort == "transfer":
            extra["paired_tokens"] = transfer.paired_tokens(measured_rows)
        if cohort == "indexed":
            extra["panels"] = {}
            for label, topics in (("transfer", queue_order.TRANSFER), ("holdout", queue_order.HOLDOUT)):
                panel = {"records-" + code for pair in topics.values() for code in pair}
                matched = [r for r in measured_rows if r["case"] in panel]
                extra["panels"][label] = dict(
                    paired_tokens=transfer.paired_tokens(matched, arms),
                    effort={arm: effort_summary([r for r in matched if r["arm"] == arm]) for arm in arms},
                    pairs_pass={arm: sum(pairs[t][0][arm] == "pass" for t in topics) for arm in arms})
        positions = {(name, arm): pos for name, sequence in order for pos, arm in enumerate(sequence, 1)}
        extra["by_position"] = {
            arm: {str(pos): effort_summary([row for row in measured_rows if row["arm"] == arm
                                            and positions[row["case"], arm] == pos])
                  for pos in range(1, len(arms) + 1)}
            for arm in arms
        }
    extra["turn_audit"] = turn_audit(measured_rows, results, arms)
    effort = {arm: effort_summary([r for r in measured_rows if r["arm"] == arm]) for arm in arms}
    failures = [{"trial": t, "case": name, "arm": arm, "scores": outcome}
                for (t, name, arm), outcome in results.items() if not outcome.get("joint")]
    return dict(**extra, cohort=cohort, effort=effort, failures=failures,
                client=next(iter(clients), None), order=order,
                distinct_topics=len(pairs_by_topic), cases_per_arm=len(names) * trials,
                pairs_per_arm=len(pairs_by_topic) * trials, pairs=pairs,
                totals={arm: {f: totals[arm][f] for f in fields} for arm in arms},
                complete=all(not totals[arm]["pairs_incomplete"] for arm in arms))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--cohort", choices=COHORTS, required=True)
    parser.add_argument("--queue-seed", type=int, help="preselected mixed queue seed")
    parser.add_argument("--trials", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    try:
        summary = report(args.directory, args.cohort, args.trials, queue_seed=args.queue_seed)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
