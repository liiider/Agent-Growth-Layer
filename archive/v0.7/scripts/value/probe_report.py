"""Paired fallback and budget checks on requests covered by the earlier model runs."""

from collections.abc import Callable

from benchmark.protocol import check
from scripts.value import answer_scoring, probe_scores, procedure_scores
from scripts.value import probe_study as study
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI

Read = Callable[[str], Row]


def accept(right: int, wrong: int, expert: int, before: Row, model: Row) -> bool:
    return bool(right and 10 * right >= 9 * expert and 99 * (right + wrong) <= 100 * right
                and 10 * (model["gain"] - model["loss"]) >= before["n"]
                and model["gain"] >= 2 * model["loss"] and model["f1"] >= before["f1"])


def calls(read: Read, name: str, cases: list[Row]) -> list[Row]:
    stages = ["answers", "adaptive"] + (["effect"] if name == WIKI else [])
    old = []
    for stage in stages:
        control = "B" if stage == "adaptive" else "S"
        data = read(name + "-" + stage)
        check(data["source"] == name, "Unexpected source")
        batch = [q for q in data["rows"] if q["arm"] == control]
        for row in batch:
            answer_scoring.verify(row, with_clips=stage == "answers")
        old.extend(batch)
    size = 600 if name == WIKI else 200
    check([q["id"] for q in old] == sorted(q["id"] for q in cases)[:size],
          "Different recipient sequence")
    return old


def fallback(
    cases: list[Row], old: list[Row], grades: Row, predictions: Row,
) -> Row:
    by_id = {q["id"]: q for q in cases}
    subset = [by_id[v["id"]] for v in old]
    options = {q["id"]: grades[q["id"]] for q in subset if q["id"] in grades}
    stats = {}
    for method, choices in predictions.items():
        picks = [choices[q["id"]] for q in subset]
        result = procedure_scores.measure(subset, old, options, picks)
        stats[method] = {k: result[k] for k in (
            "correct", "gain", "loss", "replaced", "selected_correct", "f1", "role_net",
            "input_saved", "time_saved_us",
        )}
    before = answer_scoring.summarize(old, with_clips=False)
    return {"before": {"n": len(old), **before}, "after": stats}


def _gate(stats: Row) -> Row:
    trials = list(stats.values())
    passed = {}
    for method in trials[0]:
        if "." in method and not method.endswith(".20") or method == "weighted.20":
            continue
        valid = [r["weighted.20"]["correct"] >= r[method]["correct"] + 10
                 and r["weighted.20"]["wrong"] <= r[method]["wrong"] for r in trials]
        passed[method] = sum(valid)
    return passed


def replay(read: Read) -> Row:
    raw, lock, grades, truth = probe_scores.validate(read)
    choices, tests, costs = probe_scores.collect(raw, lock, truth)
    reports = {}
    for name in study.SOURCES:
        cases = raw[name]
        manual = {q["id"]: q.get("expert") for q in cases}
        old = calls(read, name, cases)
        selected = {**choices["0"], "expert": manual}
        results = fallback(cases, old, grades[name], selected)
        stats = {}
        for seed, group in choices.items():
            stats[seed] = {
                method: probe_scores.direct(cases, {k: pred[k] for k in manual}, truth)
                for method, pred in {**group, "expert": manual}.items()
            }
        active = stats["0"]["weighted.20"]
        gate = accept(active["correct"], active["wrong"], stats["0"]["expert"]["correct"],
                      results["before"], results["after"]["weighted.20"])
        coverage = {s: t[name] for s, t in tests.items()}
        reports[name] = {
            "amended": probe_scores.compare_coverage(coverage), "direct": gate,
            "comparisons": _gate(stats), "actions": stats,
            "coverage": coverage, "fallback": results,
        }
    return {"reviews": costs, "trials": reports}
