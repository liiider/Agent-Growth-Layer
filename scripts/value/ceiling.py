"""Optimistic bounds for changing context, using observed model answers only."""

from benchmark.protocol import check
from scripts.value import bridge_scores, positive, projection_scores, votes
from scripts.value.decisions import Row
from scripts.value.positive_inputs import WIKI

FEES = ("input_tokens", "elapsed_us")


def floor_cost(rows: list[Row], count: int, metric: str) -> int | None:
    """Cheapest set of readings with at least count correct. No routing cost."""
    check(type(count) is int and count >= 0 and metric in FEES, "Invalid target")
    extra = []
    total = 0
    for row in rows:
        best = min(r[metric] for r in row.values())
        total += best
        right = [r[metric] for r in row.values() if r["exact"]]
        if right:
            extra.append(min(right) - best)
    return total + sum(sorted(extra)[:count]) if len(extra) >= count else None


def analyze(rows: list[Row], simple: str) -> Row:
    check(bool(rows) and bool(simple) and set(simple) <= rows[0].keys()
          and all(r.keys() == rows[0].keys() for r in rows), "Incomplete alternatives")
    right = {k: sum(r[k]["exact"] for r in rows) for k in rows[0]}
    fees = {k: {f: sum(q[k][f] for q in rows) for f in FEES} for k in right}
    attainable = sum(any(v["exact"] for v in q.values()) for q in rows)
    plain = sum(any(q[k]["exact"] for k in simple) for q in rows)

    def compare(keys: str) -> Row:
        arm = min(keys, key=lambda k: (-right[k], *(fees[k][f] for f in FEES), k))
        current = right[arm]
        need = current + (15 * len(rows) + 99) // 100
        minimum = {f: floor_cost(rows, current, f) for f in FEES}
        cost = floor_cost(rows, need, "input_tokens")
        return {
            "arm": arm, "correct": current, **fees[arm], "headroom": attainable - current,
            "possible_accuracy": attainable >= need, "upgrade_input": cost,
            "within_input": cost is not None and cost <= fees[arm]["input_tokens"],
            "floor": minimum, "possible_halving": all(
                v is not None and 2 * v <= fees[arm][f] for f, v in minimum.items()
            ),
        }

    return {
        "n": len(rows), "plain_any": plain, "any": attainable, "only_added": attainable - plain,
        "all_missed": len(rows) - attainable, "plain": compare(simple),
        "strong": compare("".join(sorted(right))),
    }


def _readings(read: votes.Read) -> list[Row]:
    earlier = read(WIKI + "-context")
    base = projection_scores._baseline(read("projection-inputs"), read("projection"), earlier)
    groups = [r["fold"] for r in read("ranking")["studies"][WIKI]["rows"]]
    folds = dict(zip(read(WIKI + "-reading")["keys"], groups, strict=True))
    data = bridge_scores._models(read("bridge-inputs"), read("bridge"), earlier, base, folds)
    return list(data.values())


def replay(read: votes.Read) -> Row:
    grouped: Row = {}
    truth = read("positive")["grades"]
    for name, trial in read("windows")["trials"].items():
        for row in trial["calls"]:
            key, side = row["id"], positive.CODES[row["letter"]]
            grouped.setdefault(key, {})[name[-1]] = {
                **row, "exact": truth[key]["marks"][side]["exact"],
            }
    result = {
        label: analyze([{k: t[k] for k in keys} for t in grouped.values()], keys[:2])
        for label, keys in (("natural", "FHMG"), ("missing", "ZJD"))
    }
    result["reading"] = analyze(_readings(read), "BFPL")
    pooled = []
    for source in read("context-read")["studies"]:
        samples: Row = {}
        for row in read(source + "-context")["rows"]:
            if row["arm"] in "BPHWEC":
                samples.setdefault(row["id"], {})[row["arm"]] = row
        check(len(samples) == 100 and all(len(s) == 6 for s in samples.values()),
              "Incomplete context sample")
        result[source] = analyze(list(samples.values()), "BPH")
        pooled.extend(samples.values())
    result["pooled"] = analyze(pooled, "BPH")
    return result
