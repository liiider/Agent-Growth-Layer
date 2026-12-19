"""Pair first-use decisions with the original reader and charge fit time once per fold."""

import re
from collections import Counter

from benchmark.protocol import check, hash_value
from scripts.value import projection_scores as comparison
from scripts.value import route_trial as trial
from scripts.value.decisions import Row


def check_terms(features: Row, rows: list[Row]) -> None:
    check(features.keys() == {q["workflow"] for q in rows} and all(
        terms and terms == sorted(set(terms)) and all(
            re.fullmatch("[0-9a-f]{64}", t) for t in terms
        ) for terms in features.values()
    ), "Malformed vocabularies")


def overhead(batch: Row, method: str) -> list[int]:
    folds = batch["folds"]
    if method not in ("T", "U"):
        return [0] * len(folds)
    sizes = Counter(folds)
    seen = Counter()
    times = []
    for h in folds:
        cost = batch["audit"][str(h)]["trees"][method]["elapsed_us"]
        per, remainder = divmod(cost, sizes[h])
        times.append(per + int(seen[h] < remainder))
        seen[h] += 1
    return times


def apply(q: Row, method: str, probe: Row, fee: int, grades: Row, default: Row) -> Row:
    opened = q["heading"] + sum(q["bodies"][i] for i in probe["opened"])
    local = {"elapsed_us": probe["elapsed_us"] + fee, "bytes": opened}
    case = {"id": q["id"], "bytes": q["bytes"], "probes": {method: local},
            "decisions": {method: probe["side"]}}
    return comparison.apply(case, method, grades, default)


def compare(rows: list[Row], batch: Row, grades: Row, baseline: Row) -> Row:
    groups = batch["folds"]
    sets = {
        "B": [{**baseline[q["id"]], "opened": q["bytes"]} for q in rows],
        "A": [comparison.apply(q, "A", grades[q["id"]], baseline[q["id"]]) for q in rows],
    }
    fit_us = {}
    fields = {}
    for method in trial.METHODS:
        fees = overhead(batch, method)
        probes = [batch["records"][q["id"]][method] for q in rows]
        fit_us[method] = sum(fees)
        chosen = [
            apply(q, method, probe, fee, grades[q["id"]], baseline[q["id"]])
            for q, probe, fee in zip(rows, probes, fees, strict=True)
        ]
        sets[method] = chosen
        if method != "K":
            by_field: Row = {}
            for probe, row in zip(probes, chosen, strict=True):
                key = probe["plan"]["field"] or "none"
                group = by_field.setdefault(key, {"n": 0, "direct": 0, "right": 0})
                group["n"] += 1
                group["direct"] += int(row["direct"])
                group["right"] += int(row["direct"] and row["exact"])
            fields[method] = by_field
    against = {k: comparison._vs(v, sets["T"], groups) for k, v in sets.items() if k != "T"}
    return {
        "fit_us": fit_us, "fields": fields,
        "arms": {k: comparison.summarize(v) for k, v in sets.items()}, "vs": against,
        "retrieval": all(against[k]["passed"] for k in "KP"),
        "architecture": all(against[k]["passed"] for k in "KPU"),
    }


def replay(lock: Row, source: Row, raw: Row, common: Row) -> Row:
    check(lock["protocol"] == trial.PROTOCOL and lock["parent"] == hash_value(source)
          and raw["study"] == lock["parent"] and set(lock["trials"]) == set(trial.SPLITS),
          "Changed source or study")
    rows, grades = source["rows"], raw["grades"]
    features = lock["terms"]
    check_terms(features, rows)
    baseline = comparison._baseline(source, raw, common)
    trials = {}
    for split in trial.SPLITS:
        batch = trial.run(rows, features, split, lambda k: grades[k]["winner"],
                          capture=lock["trials"][split])
        trials[split] = compare(rows, batch, grades, baseline)
    return trials
