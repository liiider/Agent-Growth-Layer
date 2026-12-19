"""Recount the last registered revision; compare each against the same input and fallback."""

from benchmark.protocol import check, hash_value
from scripts.value import outcome_scores, partial_review, partial_scores, step_scores, support_sets
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import TRIALS
from scripts.value.procedures import WORKERS


def _changes(older: Row, newer: Row) -> Row:
    first, second = older["trajectory"], newer["trajectory"]
    old_losses, new_losses = (sum(r[-1] for r in t["changes"]) for t in (first, second))
    result = {"losses": [old_losses, new_losses], "halved": bool(old_losses)
              and 2 * new_losses <= old_losses}
    return result


def _gates(prior: Row, earlier: Row, updated: Row, n: str) -> Row:
    before = earlier["experiments"]["0"][n]
    now = updated["experiments"][n]
    manual = prior["results"]["400"]["arms"]["expert"]
    target = now["parts"]
    compare = {}
    for k, candidate in (("partial", before["parts"]), ("largest", now["largest"])):
        base = earlier if k == "partial" else {"trajectory": updated["largest_trace"]}
        change = _changes(base, updated)
        compare[k] = {**change, "passed": outcome_scores.wins(target["n"], target, candidate)
                      and target["loss"] <= candidate["loss"] and change["halved"]}
    return {
        **compare,
        "model": target["signal"],
        "over_count": partial_review.safe_change(before["count"], target),
        "expert": (100 * (target["correct"] - manual["correct"]) >= 2 * target["n"]
                   and target["input_saved"] >= manual["input_saved"]),
        "vs": {k: outcome_scores.wins(target["n"], target, now[k]) for k in ("own", *WORKERS)},
    }


def recount(
    orders: Row, data: Row, grades: Row, models: Row, name: str, prior: Row, previous: Row,
) -> Row:
    source, stage, arm, _ = TRIALS[name]
    calls = [r for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm]
    rows = data["trials"][name]
    scores = grades["scores"][name]
    step_scores.validate(rows, calls, scores)
    original = partial_scores.ordered(orders)
    trace = outcome_scores.trajectory(original, rows, calls, scores, book=support_sets.Witnesses())
    largest = outcome_scores.trajectory(
        original, rows, calls, scores, book=support_sets.Witnesses("largest"),
    )
    all_runs = {}
    locks = {}
    errors = {}
    for size in (40, len(original)):
        records = original[:size]
        choices = support_sets.all_choices(records, rows)
        check(choices == support_sets.all_choices(list(reversed(records)), rows),
              "History order affected the final result")
        locks[str(size)] = hash_value(choices)
        errors[str(size)] = support_sets.failed_checks(records)
        scores_now = step_scores.compare(data["history"], rows, calls, scores, choices)["arms"]
        states = [r for r in trace["changes"] if r[0] <= size]
        state = states[-1][1:4] if states else [prior["baseline"]["exact"], 0, 0]
        check(state == [scores_now["parts"][k] for k in
                        ("correct", "replaced", "replaced_wrong")], "Prefix mismatch")
        all_runs[str(size)] = scores_now
    result = {"predictions": locks, "trajectory": trace, "experiments": all_runs,
              "largest_trace": largest, "failed_checks": errors}
    result["tests"] = _gates(prior, previous, result, str(len(original)))
    return result
