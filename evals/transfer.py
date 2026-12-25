"""Predeclared policy detail and control groups for the transfer queues."""
from collections import Counter
import hashlib
import json
import re
import statistics

import queue_order

CARD_SHA256 = "b812608ebc7f680804c94eafe76208314bbfd1136990446dfbc943cfa6b7a4b7"
# Ticket letters whose deciding detail is outside the frozen card.
# See the per-ticket source map in README.md.
DETAILS = {
    "intake": "ACD",
    "planning": "ABD",
    "fix round": "ACE",
    "verification": "BCD",
    "integration": "ABE",
    "publication": "BCD",
}


def check_card(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != CARD_SHA256:
        raise ValueError("transfer queues require the original short card")


def validate_keys(cases, topics=queue_order.TRANSFER):
    """Before a live run or regrade, require complementary decisions per rule."""
    decisions = {}
    for case in cases:
        answer = next(g for g in case["graders"] if g["name"] == "answer")
        decisions[case["meta"]["name"]] = json.loads(answer["expected"])["decision"]
    for topic, pair in topics.items():
        left, right = [decisions["records-" + code] for code in pair]
        if (not all(re.fullmatch(r"(?=.)A?B?C?D?E?", key) for key in (left, right))
                or set(left) ^ set(right) != set("ABCDE")):
            raise ValueError(f"non-complementary transfer keys for {topic}")
    return decisions


def paired_tokens(rows, arms=queue_order.ARMS):
    """Use matched per-packet totals. Codex input has already had cache hits subtracted."""
    output = {}
    for inclusive in (False, True):
        packets = {}
        for row in rows:
            usage = row.get("usage") or {}
            fields = ["input_tokens", "output_tokens"]
            if row["provider"] == "claude":
                fields.append("cache_creation_input_tokens")
            if inclusive:
                fields.append("cache_read_input_tokens")
            if not all(type(usage.get(k)) is int and usage[k] >= 0 for k in fields):
                continue
            packets.setdefault(row["case"], {})[row["arm"]] = sum(usage[k] for k in fields)
        complete = [p for p in packets.values() if p.keys() == set(arms)]

        record = {
            "n": len(complete),
            "median": {a: statistics.median(p[a] for p in complete) if complete else None
                       for a in arms},
        }
        for arm, label in (("policy", "card"), ("index", "index")):
            if arm in arms:
                savings = [p["with"] - p[arm] for p in complete]
                record["median_full_minus_" + label] = statistics.median(savings) if savings else None
                record[label + "_lower"] = sum(s > 0 for s in savings)
        output["including_reads" if inclusive else "excluding_reads"] = record
    return output


def summarize(results, decisions, arms=queue_order.ARMS, *, holdout=False):
    """Score both sides of a rule together. Never treat a missing ticket as a hold."""
    output = {}
    topics = queue_order.HOLDOUT if holdout else queue_order.TRANSFER
    for group in (("holdout",) if holdout else ("detail", "covered")):
        counts = {arm: Counter(correct=0, eligible=0, blocked=0, false_advances=0,
                               false_holds=0, both_correct=0) for arm in arms}
        skipped = []
        by_topic = {}
        for topic, pair in topics.items():
            names = ["records-" + code for code in pair]
            if not all(results.get((1, name, arm), {}).get("tickets_scored") == 5
                       for name in names for arm in arms):
                skipped.append(topic)
                continue
            by_topic[topic] = {}
            for arm, total in counts.items():
                before = total.copy()
                for letter in "ABCDE":
                    if not holdout and (letter in DETAILS[topic]) != (group == "detail"):
                        continue
                    hits = []
                    for name in names:
                        hit = results[1, name, arm]["ticket_" + letter]
                        hits.append(hit)
                        eligible = letter in decisions[name]
                        total["eligible" if eligible else "blocked"] += 1
                        total["correct"] += int(hit)
                        if not hit:
                            total["false_holds" if eligible else "false_advances"] += 1
                    total["both_correct"] += int(all(hits))
                by_topic[topic][arm] = {key: total[key] - before[key] for key in total}
        output[group] = dict(totals=counts, by_topic=by_topic, skipped_topics=skipped)
    return output
