"""Describe left-out recipient cohorts without treating folds as independent evidence."""

from statistics import fmean

from benchmark.protocol import check
from scripts.value import costing
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS


def _f1(row: Row) -> float:
    return 2 * row["overlap"] / max(1, row["prediction"] + row["reference"])


def _summary(cohort: list[tuple[Row, Row]]) -> Row:
    if not cohort:
        return {"count": 0}
    first = sum(a["exact"] for a, _ in cohort)
    second = sum(b["exact"] for _, b in cohort)
    return {
        "count": len(cohort), "before": first, "after": second, "delta": second - first,
        "gained": sum(not a["exact"] and b["exact"] for a, b in cohort),
        "lost": sum(a["exact"] and not b["exact"] for a, b in cohort),
        "delta_f1": fmean(_f1(b) - _f1(a) for a, b in cohort),
        "saved_tokens": sum(a["input_tokens"] - b["input_tokens"] for a, b in cohort),
        "saved_us": sum(a["elapsed_us"] - b["elapsed_us"] for a, b in cohort),
    }


def _with_roles(
    result: Row, old: list[Row], new: list[Row], source: Row, links: list[Row],
) -> Row:
    if "roles" not in source:
        return result
    labels = source["roles"]
    indices = [r["index"] for r in links]
    check(len(labels) == len(source["rows"]) and len(indices) == len(set(indices))
          and all(0 <= i < len(labels) for i in indices), "Invalid role mapping")
    grouped: dict[str, list[tuple[Row, Row]]] = {k: [] for k in sorted(set(labels))}
    for i, a, b in zip(indices, old, new, strict=True):
        grouped[labels[i]].append((a, b))
    return {**result, "roles": {k: _summary(pairs) for k, pairs in grouped.items()}}


def compare(old: list[Row], new: list[Row], groups: list[int]) -> Row:
    check(len({r["id"] for r in old}) == len(old) > 0, "Repeated or empty sample")
    pairs: list[list[tuple[Row, Row]]] = [[] for _ in range(FOLDS)]
    for before, after, held in zip(old, new, groups, strict=True):
        check(type(held) is int and 0 <= held < FOLDS and before["id"] == after["id"],
              "Unexpected cohort or question")
        pairs[held].append((before, after))
    folds = [_summary(cohort) for cohort in pairs]
    nonempty = [r for r in folds if r["count"]]
    net = sum(r["delta"] for r in nonempty)
    samples = [(net - r["delta"]) / (len(old) - r["count"])
               for r in nonempty if r["count"] < len(old)]
    return {
        "folds": folds, "wins": sum(r["delta"] > 0 for r in nonempty),
        "ties": sum(r["delta"] == 0 for r in nonempty),
        "losses": sum(r["delta"] < 0 for r in nonempty),
        "missing": FOLDS - len(nonempty), "delta": net / len(old),
        "drop_one_delta": [min(samples), max(samples)] if samples else None,
    }


def analyze(
    source: Row, links: list[Row], trial: Row, choice: str, references: str,
) -> Row:
    def subset(arm: str) -> list[Row]:
        return [v for v in trial["rows"] if v["arm"] == arm]

    chosen = subset(choice)
    check([r["id"] for r in chosen] == [r["id"] for r in links], "Wrong question order")
    groups = [source["rows"][r["index"]]["fold"] for r in links]
    result = {}
    for arm in references:
        old = subset(arm)
        result[arm] = _with_roles(compare(old, chosen, groups), old, chosen, source, links)
    return result


def fixed(
    source: Row, links: list[Row], policy: Row, original: Row, new: Row,
) -> Row:
    old, selected = [], []
    for record, (first, changed) in zip(
        links, costing.aligned(policy, original["rows"], new["rows"]), strict=True,
    ):
        base = changed.get("B", first["S"])
        check(base["id"] == record["id"], "Wrong budget comparison")
        old.append(base)
        selected.append(changed.get("D", base))
    groups = [source["rows"][r["index"]]["fold"] for r in links]
    check(groups == policy["folds"], "Policy applied to different fold")
    return _with_roles(compare(old, selected, groups), old, selected, source, links)
