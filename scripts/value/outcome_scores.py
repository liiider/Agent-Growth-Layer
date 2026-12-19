"""Recompute acquisition, transfer errors and the marginal effect of every reviewed task."""

from benchmark.protocol import check, hash_value
from scripts.value import (
    outcome_review,
    outcome_study,
    partial_review,
    step_inputs,
    step_scores,
    support_sets,
)
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import TRIALS


def efficient(before: int, full: Row, fewer: Row) -> bool:
    return (full["correct"] > before
            and 5 * (fewer["correct"] - before) >= 4 * (full["correct"] - before)
            and 2 * fewer["replaced_wrong"] <= full["replaced_wrong"])


def wins(n: int, candidate: Row, control: Row) -> bool:
    return (100 * (candidate["correct"] - control["correct"]) >= 2 * n
            and candidate["f1"] >= control["f1"]
            and candidate["replaced_wrong"] <= control["replaced_wrong"])


def trajectory(
    selected: list[Row], tasks: list[Row], calls: list[Row], grades: Row, *,
    book: partial_review.Support | support_sets.Witnesses | None = None,
) -> Row:
    policy = book if book is not None else outcome_review.Book()
    changes = []
    better = worse = 0
    current = {r["id"]: (False, r["exact"]) for r in calls}
    for n, row in enumerate(selected, 1):
        if isinstance(policy, outcome_review.Book):
            policy.add(row, row["verified"])
        else:
            policy.add(row)
        gains = losses = 0
        changed = False
        for task, call in zip(tasks, calls, strict=True):
            if not task.get("options") or outcome_review.goal(task) != outcome_review.goal(row):
                continue
            key = task["id"]
            choice = policy.propose(task)
            updated = choice is not None, grades[key][choice]["exact"] if choice else call["exact"]
            gains += updated[1] and not current[key][1]
            losses += current[key][1] and not updated[1]
            changed |= current[key] != updated
            current[key] = updated
        if changed:
            better += gains > losses
            worse += losses > gains
            changes.append([n, sum(v for _, v in current.values()),
                            sum(d for d, _ in current.values()),
                            sum(d and not v for d, v in current.values()), gains, losses])
    return {"changes": changes, "improvements": better, "drops": worse}


def _test(rows: list[Row], stats: Row, prior: Row) -> Row:
    n = len(rows)
    primary = stats["0"]["40"]
    chosen = primary["active"]["parts"]
    simple = prior["results"]["400"]["arms"]["expert"]
    tests = {
        "model": chosen["signal"],
        "efficiency": efficient(prior["baseline"]["exact"],
                                prior["results"]["400"]["arms"]["parts"], chosen),
        "expert": (100 * (chosen["correct"] - simple["correct"]) >= 2 * n
                   and chosen["input_saved"] >= simple["input_saved"]),
        "vs": {k: wins(n, chosen, arm) for k, arm in primary["active"].items() if k != "parts"},
    }
    for method in ("random", "frequency"):
        tests[method] = sum(
            wins(n, s["40"]["active"]["parts"], s["40"][method]["parts"])
            for s in stats.values()
        )
    return tests


def replay(
    orders: Row, data: Row, grades: Row, prior: Row, models: Row, reports: Row, split: str,
) -> Row:
    check(orders["history"] and grades["inputs"] == hash_value(data), "Mismatched inputs")
    step_inputs.replay(data, prior, split)
    outcome_study.verify(orders, data)
    measured = {}
    output: Row = {}
    for name, tasks in data["trials"].items():
        source, stage, arm, _ = TRIALS[name]
        calls = [r for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm]
        scores = grades["scores"][name]
        step_scores.validate(tasks, calls, scores)
        measured[name] = calls
        history = [orders["history"][i] for i in orders["sequences"]["0"]["active"]]
        trace = trajectory(history, tasks, calls, scores)
        output[name] = {"trajectory": trace, "experiments": {}}

    audit = []
    for seed, count, method, name, proposals in outcome_study.proposals(orders, data):
        audit.append([seed, count, method, name, hash_value(proposals)])
        experiment = step_scores.compare(
            data["history"], data["trials"][name], measured[name], grades["scores"][name],
            proposals,
        )
        stats = output[name]["experiments"].setdefault(str(seed), {}).setdefault(str(count), {})
        stats[method] = experiment["arms"]
    if split == "first":
        check(hash_value(audit) == orders["first"], "First choices changed")
    for name, result in output.items():
        stats = result["experiments"]
        result["tests"] = _test(data["trials"][name], stats, reports[name])
        history = result["trajectory"]["changes"]
        for n, study in stats["0"].items():
            state = [row for row in history if row[0] <= int(n)]
            _, exact, taken, wrong, *_ = state[-1] if state else (
                0, reports[name]["baseline"]["exact"], 0, 0,
            )
            arm = study["active"]["parts"]
            counts = [arm[k] for k in ("correct", "replaced", "replaced_wrong")]
            check([exact, taken, wrong] == counts,
                  "Prefix and batch disagree")
    return {"predictions": hash_value(audit), "reports": output}
