"""Describe left-out recipient cohorts without treating folds as independent evidence."""

from statistics import fmean

from benchmark.protocol import check
from scripts.value import costing
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS


def _f1(row: Row) -> float:
    return 2 * row["overlap"] / max(1, row["prediction"] + row["reference"])


def compare(old: list[Row], new: list[Row], groups: list[int]) -> Row:
    check(len({r["id"] for r in old}) == len(old) > 0, "Repeated or empty sample")
    pairs: list[list[tuple[Row, Row]]] = [[] for _ in range(FOLDS)]
    for before, after, held in zip(old, new, groups, strict=True):
        check(type(held) is int and 0 <= held < FOLDS and before["id"] == after["id"],
              "Unexpected cohort or question")
        pairs[held].append((before, after))
    folds: list[Row] = []
    for cohort in pairs:
        if not cohort:
            folds.append({"count": 0})
            continue
        first = sum(a["exact"] for a, _ in cohort)
        second = sum(b["exact"] for _, b in cohort)
        folds.append({
            "count": len(cohort), "before": first, "after": second, "delta": second - first,
            "gained": sum(not a["exact"] and b["exact"] for a, b in cohort),
            "lost": sum(a["exact"] and not b["exact"] for a, b in cohort),
            "delta_f1": fmean(_f1(b) - _f1(a) for a, b in cohort),
            "saved_tokens": sum(a["input_tokens"] - b["input_tokens"] for a, b in cohort),
            "saved_us": sum(a["elapsed_us"] - b["elapsed_us"] for a, b in cohort),
        })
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
    return {k: compare(subset(k), chosen, groups) for k in references}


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
    return compare(old, selected, groups)
