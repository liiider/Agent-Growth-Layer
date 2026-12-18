"""Additional paired trials for a recommendation to shorten a workflow's input."""

from collections.abc import Iterator
from typing import TextIO

from benchmark.protocol import check, hash_value
from scripts.value.answer_scoring import paired_changes, summarize, verify
from scripts.value.answers import Choose, Request, mark, record, render
from scripts.value.decisions import Row

ARMS = "BLIDT"
MAPPING = dict(zip(ARMS, "SSPTT", strict=True))


def requests(key: str, plan: Row) -> list[tuple[str, int]]:
    b, k = plan["baseline"], plan["candidate"]
    if not k:
        return [("B", b)] if b < 5 else []
    choices = {"B": b, "T": 5, "L": k, "D": k, "I": k}
    arms = sorted(ARMS, key=lambda arm: hash_value(["paired-cost-v1", key, arm]))
    return [(arm, choices[arm]) for arm in arms]


def schedule(items: list[Row], rule: Row) -> Iterator[Request]:
    for item, fold in zip(items, rule["folds"], strict=True):
        for arm, count in requests(item["id"], rule["plans"][fold]):
            yield (item["id"], arm), render(item, MAPPING[arm], count)


def collect_new(items: list[Row], rule: Row, choose: Choose, stream: TextIO) -> None:
    record(schedule(items, rule), choose, stream)


def grade_new(
    items: list[Row], rule: Row, refs: dict[str, list[str]], calls: list[Row],
) -> list[Row]:
    counts = {(x["id"], arm): min(n, len(x["passages"][MAPPING[arm]]))
              for x, f in zip(items, rule["folds"], strict=True)
              for arm, n in requests(x["id"], rule["plans"][f])}
    return [{**mark(req, row, refs), "passages": counts[req[0]]}
            for req, row in zip(schedule(items, rule), calls, strict=True)]


def thresholds(base: Row, new: Row, preserved: bool) -> bool:
    return (
        preserved and new["input_tokens"] * 100 <= base["input_tokens"] * 70
        and new["elapsed_us"] * 100 <= base["elapsed_us"] * 75
        and all(new[key] + 0.01 + 1e-12 >= base[key] for key in ("em", "f1"))
    )


def _increment(candidate: Row, reference: Row, delta: float) -> bool:
    return (candidate["em"] + 1e-12 >= reference["em"] + delta
            and candidate["f1"] >= reference["f1"])


def _aligned(rule: Row, original: list[Row], new: list[Row]) -> Iterator[tuple[Row, Row]]:
    by_id: dict[str, Row] = {}
    for row in original:
        by_id.setdefault(row["id"], {})[row["arm"]] = row
    index = 0
    for (key, old), fold in zip(by_id.items(), rule["folds"], strict=True):
        group = {}
        for arm, count in requests(key, rule["plans"][fold]):
            check(index < len(new), "Missing measurements")
            row = new[index]
            index += 1
            before = old[MAPPING[arm]]
            check(row["id"] == key and row["arm"] == arm
                  and row["passages"] == min(before["passages"], count),
                  "Unexpected order or passage count")
            verify(row, with_clips=False)
            if count >= before["passages"]:
                check(row["prompt_sha256"] == before["prompt_sha256"],
                      "Unchanged input had a different digest")
            group[arm] = row
        yield old, group
    check(index == len(new), "Additional measurements")


def measure(rule: Row, original: list[Row], new: list[Row]) -> Row:
    groups: dict[str, list[Row]] = {arm: [] for arm in ARMS}
    overall: dict[str, list[Row]] = {"B": [], "D": []}
    repeated = []
    for old, group in _aligned(rule, original, new):
        reference = group.get("B", old["S"])
        overall["B"].append(reference)
        overall["D"].append(group.get("D", reference))
        if "D" in group:
            for arm in ARMS:
                groups[arm].append(group[arm])
            repeated.append(old["T"])

    totals = {arm: summarize(rows, with_clips=False) for arm, rows in overall.items()}
    compressed = {arm: summarize(rows, with_clips=False) for arm, rows in groups.items() if rows}
    savings = thresholds(totals["B"], totals["D"], rule["evidence_preserved"])
    learned = bool(compressed) and _increment(compressed["D"], compressed["L"], 0.05)
    shared = bool(compressed) and _increment(compressed["D"], compressed["I"], 0.02)
    return {
        "n": len(overall["D"]), "eligible": len(repeated), "calls": len(new),
        "overall": totals, "compressed": compressed, "savings": savings,
        "vs": {k: paired_changes(rows, groups["D"]) for k, rows in groups.items() if k != "D"},
        "overall_changes": paired_changes(overall["B"], overall["D"]),
        "repeated": {"T": paired_changes(repeated, groups["T"])},
        "learned": learned, "shared": shared, "savings_from_history": savings and learned,
    }
