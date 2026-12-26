"""Reapply the shipped review requirements to selected historical cases."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import probe_scores, probes
from scripts.value import probe_study as study
from scripts.value import procedures as ops
from scripts.value import review_panel as panel
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

BUDGETS = (20, 30, 40)
MAIN = "panel.40"


def evaluate(
    history: list[Row], pending: list[Row], ids: list[str], truths: dict[str, str],
    *, own: bool = False,
) -> tuple[list[str | None], Row]:
    check({r["id"] for r in history}.isdisjoint(q["id"] for q in pending), "Overlapping cases")
    taught = probes.learn(history, ids, truths.__getitem__)
    plans = {}
    for role in ops.ROLES if own else ("all",):
        plans[role] = ops._fit([q for q in taught if not own or q["role"] == role])
    operations = {f"{role}.{k}": [(op.field, op.direction) for op in proposal.operations]
                  for role, p in plans.items() for k, proposal in p.items() if proposal.operations}
    return [ops._choose(plans[q.get("role", ops.ROLES[0]) if own else "all"], q)
            for q in pending], operations


def _event(
    history: list[Row], batch: list[Row], ids: list[str], truth: dict[str, str], k: str,
) -> tuple[int, int, int]:
    original, before = evaluate(history, batch, ids, truth)
    revised = {**truth, k: "left" if truth[k] == "right" else "right"}
    changed, after = evaluate(history, batch, ids, revised)
    errors = sum(b is not None and b != truth[row["id"]] and a != b
                 for row, a, b in zip(batch, original, changed, strict=True))
    return int(before != after), int(original != changed), errors


def stress(
    history: list[Row], batch: list[Row], ids: list[str], all_ids: list[str], truth: dict[str, str],
) -> dict[str, int]:
    effects: Counter[str] = Counter()
    for key, group in panel.groups(history).items():
        allowed = {q["id"] for q in group}
        full = [k for k in all_ids if k in allowed]
        covered = [k for k in ids if k in allowed]
        scoped = [q for q in batch if q.get("workflow") == key]
        for k in full:
            if truth[k] not in ops.SIDES:
                continue
            a, b, c = _event(group, scoped, full, truth, k)
            x, y, z = _event(group, scoped, covered, truth, k)
            effects.update(dict(events=1, observed=k in covered,
                                full_changed=a, panel_changed=x, full_impact=b, panel_impact=y,
                                missed_plan=a and not x, missed_output=b and not y,
                                full_new_error=c, panel_new_error=z))
    return dict(effects)


def enough(candidate: Row, full: Row, n: int, all_count: int, reversed_count: int) -> bool:
    return (2 * n <= all_count and full["correct"] > 0
            and 100 * candidate["correct"] >= 95 * full["correct"]
            and candidate["wrong"] <= full["wrong"] and not reversed_count
            and all(10 * candidate["roles"][k][0] >= 9 * full["roles"][k][0] for k in ops.ROLES))


def choose(order: panel.Order) -> Row:
    choices = {f"{m}.{limit}": panel.pick(order, m, limit)
               for m in panel.METHODS for limit in BUDGETS}
    choices["own"] = choices[MAIN]
    choices["all"] = [k for (k,) in order["random"]]
    choices["complete"] = [k for block in order["panel"] for k in block]
    return choices


def _changes(cases: list[Row], full: Row, proposal: Row) -> Row:
    changes = Counter({"missing": 0, "additional": 0, "opposite": 0})
    for item in cases:
        key = item["id"]
        x, y = full[key], proposal[key]
        if x != y:
            changes["missing" if y is None else "additional" if x is None else "opposite"] += 1
    return dict(changes)


def _report(
    cases: list[Row], choices: Row, truth: dict[str, str], costs: Row,
) -> Row:
    results = {}
    for name, predictions in choices.items():
        subset = {r["id"]: predictions[r["id"]] for r in cases}
        stats = probe_scores.direct(cases, subset, truth)
        results[name] = {**stats, **_changes(cases, choices["all"], subset)}
    active = results[MAIN]
    valid = enough(active, results["all"], sum(costs[MAIN]), sum(costs["all"]), active["opposite"])
    return {"passed": valid, "trials": results}


def run(raw: Row, truth: dict[str, str]) -> tuple[Row, Row]:
    experiments = {}
    stressed: Counter[str] = Counter()
    lower = []
    primary = {}
    for seed in study.SEEDS:
        totals: Row = defaultdict(dict)
        costs: Row = defaultdict(list)
        locks = []
        mismatches: Counter[str] = Counter()
        for held in range(FOLDS):
            history, pending, _ = study.divide(raw, held)
            selections = choose(panel.sequences(history, seed))
            plans = {}
            for name, ids in selections.items():
                guesses, plans[name] = evaluate(history, pending, ids, truth, own=name == "own")
                totals[name].update({r["id"]: v for r, v in zip(pending, guesses, strict=True)})
                costs[name].append(len(ids))
            for name, operations in plans.items():
                if name != "own":
                    mismatches[name] += sum(operations.get(k) != plans["all"].get(k)
                                            for k in operations.keys() | plans["all"].keys())
            locks.append(hash_value([selections, plans]))
            if seed == 0:
                lower.append(sum(panel.minimum(g) for g in panel.groups(history).values()))
                wiki = [study._strip(q) for q in raw[WIKI] if q["fold"] == held]
                stressed.update(stress(history, wiki, selections[MAIN], selections["all"], truth))
        summaries = {n: _report(raw[n], totals, truth, costs) for n in study.SOURCES}
        experiments[str(seed)] = {"costs": dict(costs), "changes": dict(mismatches),
                                  "locks": locks, "output": hash_value(totals), "scores": summaries}
        if seed == 0:
            primary = dict(totals)
    return {"seeds": experiments, "flips": dict(stressed), "minimum": lower}, primary


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Panel", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    raw, _, grades, truth = probe_scores.validate(read)
    record, _ = run(raw, truth)
    save(folder / "panel.json", {"source": hash_value(grades), "summary": record})


if __name__ == "__main__":
    main()
