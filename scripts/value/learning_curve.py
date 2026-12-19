"""What happens to a fixed follow-up after every new verified comparison?"""

from benchmark.protocol import check, hash_value
from scripts.value import incremental, procedure_inputs, procedure_scores
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.revision_study import lessons


def controls(start: list[Row], extra: list[Row], queries: list[Row]) -> Row:
    # Keep the same original shared history. Restrict only the additional observations.
    own = {k: ops._fit(start + [r for r in extra if r["role"] == k]) for k in ops.ROLES}
    choices = {
        "own": [ops._choose(own[q["role"]], q) if "role" in q else None for q in queries],
        "expert": [q.get("expert") for q in queries],
    }
    for worker in ops.WORKERS:
        partial = ops._fit([r for r in start if r["worker"] != worker] + extra)
        choices["without_" + worker] = [ops._choose(partial, q) for q in queries]
    return choices


def predict(inputs: Row, marks: Row, record: Row, suffix: str) -> Row:
    name = "next" + suffix
    prior = "main" + suffix
    tasks = inputs["trials"][name]
    history = [q for q in inputs["history"] if "workflow" in q]
    observations = lessons(inputs["trials"][prior], marks["scores"][prior])
    updates = incremental.schedule(history, observations, "add")
    choices = controls(history, observations, tasks)
    series = incremental.simulate(history, tasks, updates, "add", "local")
    check(incremental.trace(series) == record["groups"]["add" + suffix]["trace"],
          "Amendments changed")
    latest = [ops._choose(series[0][0], q) for q in tasks]
    initial = {k: v.model_dump(mode="json") for k, v in series[0][0].items()}
    check(initial == inputs["plans"], "Wrong initial proposal")
    lookup = {q["id"]: i for i, q in enumerate(tasks)}
    steps = {}
    points = {len(updates) * i // 4 for i in range(5)}
    for count, (plans, diff) in enumerate(series):
        for key, role, old, new in diff:
            i = lookup[key]
            check(latest[i] == old and tasks[i]["role"] == role, "Inconsistent history")
            latest[i] = new
        if count in points or diff:
            check(latest == [ops._choose(plans, r) for r in tasks], "Lost a decision")
            steps[str(count)] = latest.copy()
    return {"steps": steps, "controls": choices, "added": len(updates)}


def gates(stats: Row, shift: Row) -> Row:
    first, last = stats["initial"], stats["end"]
    n = first["n"]

    def improves(over: Row, margin: int) -> bool:
        return (100 * (last["correct"] - over["correct"]) >= margin * n
                and last["f1"] >= over["f1"])

    return {
        "growth": (improves(first, 5) and shift["gain"] >= 2 * shift["loss"]
                   and last["replaced_wrong"] <= first["replaced_wrong"]),
        "cross": improves(stats["own"], 2),
        "expert": (improves(stats["expert"], 0)
                   and last["input_saved"] >= stats["expert"]["input_saved"]),
    }


def pair(a: list[bool], b: list[bool]) -> Row:
    pairs = list(zip(a, b, strict=True))
    return {"gain": pairs.count((False, True)), "loss": pairs.count((True, False))}


def trial(name: str, schedule: Row, tasks: list[Row], marks: Row, runs: Row) -> Row:
    source, _, arm, size = procedure_inputs.TRIALS[name]
    calls = [r for r in runs["rows"] if r["arm"] == arm]
    check(runs["source"] == source and size == len(calls), "Wrong model batch")
    stats, outcomes = {}, {}
    for group, picks in {**schedule["steps"], **schedule["controls"]}.items():
        scores = procedure_scores.measure(tasks, calls, marks, picks)
        stats[group] = {k: scores[k] for k in (
            "n", "correct", "f1", "gain", "loss", "replaced", "input_saved", "input_fraction",
        )}
        stats[group]["replaced_wrong"] = scores["replaced"] - scores["selected_correct"]
        outcomes[group] = [marks[r["id"]][side]["exact"] if side else r["exact"]
                           for r, side in zip(calls, picks, strict=True)]
    last = str(schedule["added"])
    totals = {"initial": stats["0"], "end": stats[last],
              **{k: stats[k] for k in schedule["controls"]}}
    pairs = {k: pair(outcomes[k], outcomes[last]) for k in ("0", *schedule["controls"])}
    previous, steps = "0", {}
    for count in sorted(schedule["steps"], key=int):
        steps[count] = {**stats[count], "previous": pair(outcomes[previous], outcomes[count])}
        previous = count
    return {"tests": gates(totals, pairs["0"]), "stats": totals, "vs": pairs, "curve": steps}


def replay(inputs: Row, marks: Row, record: Row, runs: Row) -> Row:
    check(marks["lock"] == hash_value(inputs), "Wrong sealed options")
    trials = {}
    for suffix in ("", "_m"):
        name = "next" + suffix
        series = predict(inputs, marks, record, suffix)
        trials[name] = trial(name, series, inputs["trials"][name], marks["scores"][name], runs)
    return {"trials": trials, "both": {k: all(t["tests"][k] for t in trials.values())
                                      for k in ("growth", "cross", "expert")}}
