"""Compare reusing completed examples first with optimizing all required checks."""

from collections import Counter, defaultdict
from dataclasses import replace

from benchmark.protocol import check, hash_value
from scripts.value import partition, probe_scores
from scripts.value import work_results as work
from scripts.value import work_study as study
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI

METHODS = (*work.METHODS, "ready")


def ready_first(plan: work.Plan, known: set[str]) -> work.Plan:
    first = min(plan.alternatives, key=lambda offer: sum(k not in known for k in offer.ids))
    return replace(plan, original=first)


def saved(before: Row, after: Row, reference: Row, result: Row) -> bool:
    return (before["paid"] > 0 and 4 * after["paid"] <= 3 * before["paid"]
            and result["trace"] == reference["trace"]
            and result["wrong"] <= reference["wrong"]
            and result["unsupported"] <= reference["unsupported"])


def trial(
    plans: list[study.Cohort], available: set[str], expected: Row, truth: dict[str, str],
) -> Row:
    costs: dict[str, Counter[str]] = defaultdict(Counter)
    actions: dict[str, Row] = {k: {} for k in METHODS}
    seen = set()
    for plan, tasks in plans:
        known = available.intersection(plan.history)
        chosen = ready_first(plan, known)
        reviews = {name: work.review(plan, name, known, truth) for name in work.METHODS}
        reviews["ready"] = work.review(chosen, "gaps", known, truth)
        for name, result in reviews.items():
            study._cost(result, costs[name])
        for q in tasks:
            key = q["id"]
            check(key not in seen and key not in plan.history, "Overlapping assignment")
            seen.add(key)
            for name, result in reviews.items():
                action = study._preview(result, q["role"], q)
                if action:
                    actions[name][key] = action
    scores = {k: study._score(v, expected, truth, actions["cached"]) for k, v in actions.items()}
    return {"costs": {k: dict(v) for k, v in costs.items()}, "scores": scores}


def summarize(rounds: list[Row]) -> Row:
    stats = {}
    for method in METHODS:
        costs = [r["costs"][method] for r in rounds]
        scores = [r["scores"][method] for r in rounds]
        stats[method] = {
            "total": dict(sum((Counter(c) for c in costs), Counter())),
            "actions": {k: sum(s[k] for s in scores) for k in scores[0] if k != "trace"},
            "same": sum(s["trace"] == r["scores"]["cached"]["trace"]
                        for s, r in zip(scores, rounds, strict=True)),
            "vs_cached": sum(saved(r["costs"]["cached"], r["costs"][method],
                                   r["scores"]["cached"], r["scores"][method]) for r in rounds),
        }
    wins = sum(saved(r["costs"]["ready"], r["costs"]["work"], r["scores"]["cached"],
                     r["scores"]["work"]) for r in rounds)
    return {"n": len(rounds), "wins": wins, "methods": stats, "trace": hash_value(rounds)}


def replay(read: probe_scores.Read) -> Row:
    raw, _, _, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    expected = {q["id"]: q.get("expert") for q in cases}
    reference = read("work-results")["samples"]["50"]
    check(len(reference) == study.DRAWS == partition.DRAWS, "Incomplete draws")
    fixed = study.cohorts(cases)
    original, changed = [], []
    for i, before in enumerate(reference):
        known = {q["id"] for q in cases if "workflow" in q
                 and int(hash_value(["work-results-1", i, q["id"]])[:8], 16) % 100 < 50}
        current = trial(fixed, known, expected, truth)
        check(all(current[k][name] == before[k][name]
                  for k in ("costs", "scores") for name in work.METHODS), "Original trial changed")
        original.append(current)
        folds = partition.folds(cases, i)
        plans = study.cohorts([dict(q, fold=folds[q["id"]]) for q in cases])
        changed.append(trial(plans, known, expected, truth))
    result = {"original": summarize(original), "changed": summarize(changed)}
    return {**result, "passed": all(v["wins"] >= 16 for v in result.values())}
