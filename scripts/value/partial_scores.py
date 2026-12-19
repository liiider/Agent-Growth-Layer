"""Compare stop scopes and replay every outcome in the original review order."""

from benchmark.protocol import check, hash_value
from scripts.value import outcome_scores as outcomes
from scripts.value import outcome_study, partial_review, step_scores
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import TRIALS


def _losses(trace: Row) -> int:
    return sum(r[-1] for r in trace["changes"])


def ordered(orders: Row, seed: int = 0) -> list[Row]:
    return [orders["history"][i] for i in orders["sequences"][str(seed)]["active"]]


def decisions(orders: Row, tasks: list[Row]) -> Row:
    result = {}
    for seed in outcome_study.SEEDS:
        history = ordered(orders, seed)
        counts = (*outcome_study.LIMITS, len(history)) if seed == 0 else (40, len(history))
        by_count = {str(n): partial_review.choices(history[:n], tasks) for n in counts}
        full = str(len(history))
        if seed == 0:
            check(by_count[full] == partial_review.choices(list(reversed(history)), tasks),
                  "Reversing full history changed predictions")
        else:
            check(by_count[full] == result["0"][full], "Review order changed the final decision")
        result[str(seed)] = by_count
    return result


def _gate(prior: Row, previous: Row, trace: Row, reports: Row, n: int) -> Row:
    manual = prior["results"]["400"]["arms"]["expert"]
    end = reports["parts"]
    old = previous["experiments"]["0"][str(n)]["active"]["parts"]
    changes = _losses(trace)
    before = _losses(previous["trajectory"])
    gains = 100 * (end["correct"] - old["correct"]) >= 2 * end["n"]
    improves = (gains and end["f1"] >= old["f1"] and end["loss"] <= old["loss"]
                and before > 0 and 2 * changes <= before)
    return {
        "model": end["signal"], "over_intersection": improves, "losses": [before, changes],
        "vs": {m: outcomes.wins(end["n"], end, reports[m]) for m in ("own", "whole", "count")},
        "expert": (100 * (end["correct"] - manual["correct"]) >= 2 * end["n"]
                   and end["input_saved"] >= manual["input_saved"]),
        "protect": {k: partial_review.safe_change(manual, reports[k])
                    for k in partial_review.SCOPES},
        "shared": partial_review.safe_change(reports["path"], reports["terminal"]),
    }


def recount(
    orders: Row, data: Row, grades: Row, models: Row, name: str, prior: Row, previous: Row,
) -> Row:
    source, stage, arm, _ = TRIALS[name]
    calls = [r for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm]
    tasks = data["trials"][name]
    scores = grades["scores"][name]
    step_scores.validate(tasks, calls, scores)
    predictions = decisions(orders, tasks)
    history = ordered(orders)
    trace = outcomes.trajectory(history, tasks, calls, scores, book=partial_review.Support())
    reports = {}
    for seed, group in predictions.items():
        reports[seed] = {}
        for n, picks in group.items():
            if seed != "0" and n != "40":
                continue
            stats = step_scores.compare(data["history"], tasks, calls, scores, picks)["arms"]
            old = previous["experiments"][seed][n]["active"]["reviewed_manual"]
            check(stats["terminal"] == old, "Changed manual control")
            if seed == "0":
                states = [v for v in trace["changes"] if v[0] <= int(n)]
                state = states[-1][1:4] if states else [prior["baseline"]["exact"], 0, 0]
                check(state == [stats["parts"][k] for k in
                                ("correct", "replaced", "replaced_wrong")], "Changed trace")
            reports[seed][n] = stats
    gates = _gate(prior, previous, trace, reports["0"][str(len(history))], len(history))
    return {"predictions": hash_value(predictions), "trajectory": trace,
            "experiments": reports, "tests": gates}
