"""Post-hoc comparison of which uses of an existing rule to suspend after a counterexample."""

from collections import Counter, defaultdict

from benchmark.protocol import check, hash_value
from scripts.value import outcome_review, outcome_study, partial_review, step_scores
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import TRIALS
from scripts.value.procedures import WORKERS
from scripts.value.step_policy import goal


def mistakes(rows: list[Row]) -> list[Row]:
    return [r for r in rows if r.get("expert") in r.get("options", {})
            and r["options"][r["expert"]] != r["verified"]]


def blocks(selected: list[Row], tasks: list[Row]) -> list[str]:
    """Attribute each affected use once, with the most local matching witness first."""
    failed = mistakes(selected)
    observed = {r["expert"] for r in failed}
    roles = {(r["role"], r["expert"].partition(".")[2]) for r in failed}
    stopped = {op for _, op in roles}
    labels = []
    for task in tasks:
        action = task.get("expert")
        reason = ""
        if action is not None and action in task.get("options", {}):
            op = action.partition(".")[2]
            if action in observed:
                reason = "same_path"
            elif (task["role"], op) in roles:
                reason = "other_path"
            elif op in stopped:
                reason = "other_role"
        labels.append(reason)
    return labels


def selections(history: list[Row], selected: list[Row], tasks: list[Row]) -> Row:
    check(all("verified" not in q and "teaching" not in q for q in tasks),
          "Unexpected answer during selection")
    chosen = {k: partial_review.manual(selected, tasks, k) for k in partial_review.SCOPES}
    original = [r.get("expert") if r.get("expert") in r.get("options", {}) else None
                for r in tasks]
    chosen["expert"] = original
    chosen["role"] = [p if why in ("", "other_role") else None
                      for p, why in zip(original, blocks(selected, tasks), strict=True)]
    chosen["only_numbers"] = [p if p and p.partition(".")[2].startswith(("min_", "max_"))
                              else None for p in original]
    chosen["dates_too"] = [p if p and p.endswith("date") else x
                           for p, x in zip(original, chosen["only_numbers"], strict=True)]
    for w in WORKERS:
        for include in (False, True):
            records = [r for r in selected if (r["worker"] == w) == include]
            key = w if include else "exclude_" + w
            chosen[key] = partial_review.manual(records, tasks, "terminal")
    cap = sum(path in q.get("options", {})
              for path, q in zip(chosen["terminal"], tasks, strict=True))
    frequency = Counter((r["nav"], *goal(r)) for r in history if "nav" in r)
    ties = [hash_value(["match-coverage", r["id"]]) for r in tasks]
    available = [i for i, path in enumerate(original) if path]
    penalties = {
        "common": {i: -frequency[tasks[i]["nav"], *goal(tasks[i])] for i in available},
        "few_values": {i: len(set(tasks[i]["options"].values())) for i in available},
    }
    for method, cost in penalties.items():
        use = set(sorted(available, key=lambda i: (cost[i], ties[i]))[:cap])
        chosen[method] = [p if i in use else None for i, p in enumerate(original)]
    return chosen


def _redirected(
    selected: list[Row], tasks: list[Row], scores: Row, original: list[Row],
) -> Row:
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    for reason, task, call in zip(blocks(selected, tasks), tasks, original, strict=True):
        if reason:
            result = scores[task["id"]][task["expert"]]
            counts = groups[reason]
            counts["count"] += 1
            counts["direct"] += result["exact"]
            counts["fallback"] += call["exact"]
            counts["gained"] += not result["exact"] and call["exact"]
            counts["lost"] += result["exact"] and not call["exact"]
            counts["tokens"] += call["input_tokens"]
            counts["elapsed_us"] += call["elapsed_us"]
    return {k: dict(v) for k, v in groups.items()}


def _summary(arm: Row) -> Row:
    return {**{k: arm[k] for k in ("correct", "f1", "gain", "loss", "replaced", "replaced_wrong",
                                   "time_saved_us", "input_saved", "output_saved")},
            "double_harm": arm["gain"] - 2 * arm["loss"]}


def replay(orders: Row, data: Row, grades: Row, models: Row, name: str) -> Row:
    source, stage, arm, _ = TRIALS[name]
    tasks = data["trials"][name]
    scores = grades["scores"][name]
    calls = [r for r in models[f"{source}-{stage}"]["rows"] if r["arm"] == arm]
    step_scores.validate(tasks, calls, scores)
    attempts = []
    history = orders["history"]
    for s in outcome_study.SEEDS:
        for method in outcome_review.METHODS:
            indices = orders["sequences"][str(s)][method][:40]
            good = [history[i] for i in indices]
            picks = selections(history, good, tasks)
            sets = step_scores.compare(data["history"], tasks, calls, scores, picks,
                                       focus="terminal")["arms"]
            samples = {k: _summary(x) for k, x in sets.items()}
            full, stopped = samples["expert"], samples["terminal"]
            expected = (full["replaced_wrong"] * stopped["replaced"] / full["replaced"]
                        if full["replaced"] else None)
            attempts.append({
                "seed": s, "method": method, "bad": len(mistakes(good)), "arms": samples,
                "protect": partial_review.safe_change(samples["path"], stopped),
                "over_workflow": partial_review.safe_change(samples["workflow"], stopped),
                "redirected": _redirected(good, tasks, scores, calls), "expected": expected,
            })
    return {"attempts": attempts, "passed": sum(r["protect"] for r in attempts)}
