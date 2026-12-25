"""Seeded, counterbalanced order for the fresh Drupal handoff queues."""
from itertools import permutations
import random

TOPICS = {
    "upgrade": ("anise", "ginger"),
    "language": ("iris", "poppy"),
    "editor": ("sage", "mint"),
    "routing": ("dill", "basil"),
    "search": ("cumin", "fennel"),
    "moderation": ("rose", "lotus"),
}
TRANSFER = {
    "intake": ("opal", "quartz"),
    "planning": ("jade", "flint"),
    "fix round": ("agate", "garnet"),
    "verification": ("beryl", "topaz"),
    "integration": ("coral", "onyx"),
    "publication": ("jasper", "amber"),
}
HOLDOUT = {
    "migration": ("cobalt", "nickel"),
    "release": ("bronze", "brass"),
    "follow-up": ("tungsten", "silver"),
}
INDEXED = {**TRANSFER, **HOLDOUT}
QUEUES = {"mixed-queues": TOPICS, "transfer-queues": TRANSFER, "indexed-queues": INDEXED}
INDEX_ARMS = ("with", "policy", "index")
ARMS = ("with", "policy", "without")


def indexed_assignment(seed):
    """Keep the original transfer design, then a balanced block of fresh pairs."""
    rows = [[name, ["index" if arm == "without" else arm for arm in arms]]
            for name, arms in assignment(seed, TRANSFER)]
    rng = random.Random(f"holdout-{seed}")
    pairs = list(HOLDOUT.values())
    rng.shuffle(pairs)
    pairs = [rng.sample(pair, 2) for pair in pairs]
    orders = list(permutations(INDEX_ARMS))
    rng.shuffle(orders)
    for side in (0, 1):
        for pair in pairs:
            rows.append(["records-" + pair[side], list(orders.pop())])
    if {tuple(order) for _, order in rows[-6:]} != set(permutations(INDEX_ARMS)):
        raise ValueError("unbalanced holdout")
    return rows


def assignment(seed, cohort=TOPICS):
    """Each block has one variant per topic and all six guidance permutations."""
    if cohort == INDEXED:
        return indexed_assignment(seed)
    rng = random.Random(seed)
    topics = list(cohort.values())
    rng.shuffle(topics)
    groups = [topics[:3], topics[3:]]
    # Each set of three rotations places every arm once in each position.
    orders = list(permutations(ARMS))
    cycles = [[orders[i] for i in indices] for indices in ((0, 3, 4), (1, 2, 5))]
    rng.shuffle(cycles)
    for cycle in cycles:
        rng.shuffle(cycle)
    siblings = {"records-" + a: "records-" + b for pair in topics
                for a, b in (pair, pair[::-1])}
    rows = []
    for block in range(2):
        packets = []
        for group, triples in enumerate(groups):
            for index, pair in enumerate(triples):
                code = pair[group ^ block]
                order = cycles[group][(index + block) % 3]
                packets.append(["records-" + code, list(order)])
        rng.shuffle(packets)
        if block and packets[0][0] == siblings[rows[-1][0]]:
            packets[0], packets[-1] = packets[-1], packets[0]
        rows.extend(packets)
    check_balance(rows, cohort)
    return rows


def check_balance(rows, cohort=TOPICS):
    """Fail before provider calls if either block or either snapshot side is unbalanced."""
    pairs = [{"records-" + code for code in pair} for pair in cohort.values()]
    sides = [{"records-" + pair[i] for pair in cohort.values()} for i in (0, 1)]
    expected = set(permutations(ARMS))
    n = len(expected)
    if len(rows) != 2 * n or {name for name, _ in rows} != set.union(*pairs):
        raise ValueError("each queue packet must be present once")
    for block in (rows[:n], rows[n:]):
        names = {name for name, _ in block}
        if (any(len(names & pair) != 1 for pair in pairs)
                or {tuple(order) for _, order in block} != expected):
            raise ValueError("unbalanced guidance block")
    for side in sides:
        if {tuple(order) for name, order in rows if name in side} != expected:
            raise ValueError("unbalanced snapshot order")
    if {rows[n - 1][0], rows[n][0]} in pairs:
        raise ValueError("matched packets cannot be adjacent")


def arrange(cases, seed, cohort=TOPICS):
    rows = assignment(seed, cohort)
    by_name = {c["meta"]["name"]: c for c in cases}
    if len(cases) != len(rows) or set(by_name) != {name for name, _ in rows}:
        raise ValueError("select the complete queue cohort")
    return [dict(by_name[name], queue_order=arms) for name, arms in rows]


def validate(manifest, rows, cohort=TOPICS):
    """Verify the frozen seed and actual run order, including partial runs."""
    if type(manifest.get("seed")) is not int or manifest.get("provider") not in ("codex", "claude"):
        raise ValueError("invalid queue seed or provider")
    plan = assignment(manifest["seed"], cohort)
    if manifest.get("order") != plan:
        raise ValueError("queue schedule disagrees with the seed")
    planned = [(name, arm) for name, arms in plan for arm in arms]
    actual = [(r["case"], r["arm"]) for r in rows]
    if (any(r["provider"] != manifest["provider"] for r in rows)
            or actual != [key for key in planned if key in actual]):
        raise ValueError("observations do not follow the randomized schedule")
    return plan
