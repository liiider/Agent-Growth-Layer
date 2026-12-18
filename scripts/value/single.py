"""Use a single ordering per historical task, integrating over every possible pair."""

from itertools import product

from benchmark.calibration import ORDERS
from benchmark.protocol import check
from scripts.value.decisions import Row
from scripts.value.preference import ARMS, Observation, _check, _score, compare

PAIRS = len(ORDERS) ** 2


def _selections(group: list[Observation]) -> dict[str, int]:
    name = group[0].key[0]
    counts = dict.fromkeys(ARMS, 0)
    positive = [r for r in group if r.applies]
    negative = [r for r in group if not r.applies]
    for pair in product(positive, negative):
        def score(arm: str, past: tuple[Observation, ...] = pair) -> tuple[int, int, int]:
            result = _score(list(past), {name: arm})
            return result["correct"], result["exception"], -result["repeated"]
        counts[max(ARMS, key=score)] += 1
    check(sum(counts.values()) == PAIRS, "Missing history pair")
    return counts


def _metrics(group: list[Observation], counts: dict[str, int]) -> Row:
    name = group[0].key[0]
    metrics = ("correct", "exception", "repeated", "gained", "lost", "input_tokens")
    totals = dict.fromkeys(metrics, 0)
    net = []
    for arm, count in counts.items():
        policy = {name: arm}
        values = {**_score(group, policy), **compare(group, {name: "C"}, policy)}
        for key in totals:
            totals[key] += values[key] * count
        if count:
            net.append(values["gained"] - values["lost"])
    return {"sums": totals, "range": [min(net), max(net)]}


def one_round(early: list[Observation], late: list[Observation]) -> Row:
    histories = _check(early)
    held = _check(late)
    check(histories.keys() == held.keys()
          and {r.key for r in early}.isdisjoint(r.key for r in late),
          "Keep working examples and recipient tasks separate")
    selected = {name: _selections(items) for name, items in histories.items()}
    effects = {name: _metrics(items, selected[name]) for name, items in held.items()}
    expected = {k: sum(v["sums"][k] for v in effects.values()) / PAIRS
                for k in next(iter(effects.values()))["sums"]}
    fixed = {arm: _score(late, dict.fromkeys(held, arm)) for arm in ARMS}
    best = max(r["correct"] for r in fixed.values())
    passed = (expected["correct"] >= best + 8 and expected["gained"] >= 2 * expected["lost"]
              and all(expected["exception"] >= r["exception"]
                      and expected["repeated"] <= r["repeated"]
                      for r in fixed.values() if r["correct"] == best))
    exception = expected["exception"] - fixed["C"]["exception"]
    ordinary = expected["correct"] - fixed["C"]["correct"] - exception
    mix = {str(p): round((p * exception + (100 - p) * ordinary) / (len(late) / 2), 6)
           for p in (10, 50, 90)}
    return {**expected, "selection": selected,
            "ranges": {k: v["range"] for k, v in effects.items()},
            "training_tokens": sum(sum(r.tokens.values()) for r in early) / len(ORDERS),
            "by_mix": mix, "signal": passed}


def transfer(records: dict[str, list[Observation]]) -> Row:
    near = {k: [r for r in rows if r.key[1] < 2] for k, rows in records.items()}
    far = {k: [r for r in rows if r.key[1] >= 2] for k, rows in records.items()}
    return {
        source: {
            target: {"forward": one_round(near[source], far[target]),
                     "reverse": one_round(far[source], near[target])}
            for target in records
        }
        for source in records
    }
