"""Link changes in document coverage to paired answer errors and costs."""

from statistics import fmean

from benchmark.protocol import check
from scripts.value import costing
from scripts.value.decisions import Row


def completed(item: Row, arm: str, limit: int) -> bool:
    return sum(p <= limit for p in item["positions"][arm]) == item["needed"]


def _f1(item: Row) -> float:
    return (2 * item["overlap"]) / max(1, item["reference"] + item["prediction"])


def _effects(pairs: list[tuple[Row, Row]]) -> Row:
    return {
        "count": len(pairs),
        "gained": sum(b["exact"] and not a["exact"] for a, b in pairs),
        "lost": sum(a["exact"] and not b["exact"] for a, b in pairs),
        "reference_exact": sum(a["exact"] for a, b in pairs),
        "proposed_exact": sum(b["exact"] for a, b in pairs),
        "recovered_abstentions": sum(a["abstained"] and b["exact"] for a, b in pairs),
        "new_abstentions": sum(a["exact"] and b["abstained"] for a, b in pairs),
        "delta_f1": fmean(_f1(b) - _f1(a) for a, b in pairs) if pairs else None,
    }


def breakdown(
    old: list[Row], new: list[Row], before: list[bool], after: list[bool],
) -> Row:
    buckets: dict[str, list[tuple[Row, Row]]] = {
        key: [] for key in ("both", "neither", "gained", "lost")
    }
    for a, b, first, second in zip(old, new, before, after, strict=True):
        check(a["id"] == b["id"], "Different questions")
        key = ("lost", "both")[second] if first else ("neither", "gained")[second]
        buckets[key].append((a, b))
    return {key: _effects(pairs) for key, pairs in buckets.items()}


def _per_correct(rows: list[Row]) -> Row | None:
    count = sum(x["exact"] for x in rows)
    if not count:
        return None
    return {"input": sum(x["input_tokens"] for x in rows) / count,
            "output": sum(x["output_tokens"] for x in rows) / count,
            "generation_us": sum(x["elapsed_us"] for x in rows) / count}


def compare(old: list[Row], new: list[Row], before: list[bool], after: list[bool]) -> Row:
    evidence = breakdown(old, new, before, after)
    result = _effects(list(zip(old, new, strict=True)))
    correct, wrong = result["gained"], result["lost"]
    us = sum(r["elapsed_us"] for r in old)
    delta = us - sum(r["elapsed_us"] for r in new)
    return {
        **result, "evidence": evidence, "break_even_harm": correct / wrong if wrong else None,
        "double_harm": correct - 2 * wrong,
        "wall_margin_us_per_job": delta / len(old), "wall_saved": delta / us,
        "input_saved": 1 - sum(r["input_tokens"] for r in new)
        / sum(r["input_tokens"] for r in old),
        "reference_per_correct": _per_correct(old), "proposed_per_correct": _per_correct(new),
    }


def _arm(trial: Row, arm: str) -> list[Row]:
    return [record for record in trial["rows"] if record["arm"] == arm]


def _covered(
    sample: list[Row], links: list[Row], source: Row, selection: list[Row], team: list[bool],
) -> list[bool]:
    hits = []
    for item, link, adjusted in zip(sample, links, team, strict=True):
        check(item["id"] == link["id"], "Different question in rank archive")
        ranks = source["rows"][link["index"]]
        policy = "team" if adjusted else selection[ranks["fold"]]["fixed"]
        hits.append(completed(ranks, policy, item["passages"]))
    return hits


def explain(
    name: str, ranking: Row, policy: Row, adaptive: Row, first: Row, cost: Row, second: Row,
) -> Row:
    source = ranking["studies"][name]
    plans = ranking["summary"][name]["selection"]
    first_ids, second_ids = policy["link"][name], adaptive["studies"][name]["links"]

    def inspect(a: list[Row], b: list[Row], links: list[Row], team: list[bool]) -> Row:
        before = _covered(a, links, source, plans, [False] * len(a))
        after = _covered(b, links, source, plans, team)
        return compare(a, b, before, after)

    rule = policy["summary"][name]
    pairs = list(costing.aligned(rule, first["rows"], cost["rows"]))
    reference = [g.get("B", r["S"]) for r, g in pairs]
    proposal = [g.get("D", b) for (_, g), b in zip(pairs, reference, strict=True)]
    switches = [x["team"] for x in adaptive["summary"][name]["sample"]]
    return {
        "five": inspect(_arm(first, "S"), _arm(first, "T"), first_ids, [True] * len(first_ids)),
        "fixed": inspect(reference, proposal, first_ids, ["D" in g for _, g in pairs]),
        "adaptive": inspect(_arm(second, "B"), _arm(second, "D"), second_ids, switches),
        "vs_scored": inspect(_arm(second, "H"), _arm(second, "D"), second_ids, switches),
    }
