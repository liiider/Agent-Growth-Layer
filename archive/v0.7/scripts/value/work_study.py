"""Replay closed work as independent checks. No task outcomes enter the selection step."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from agent_growth.comparison_review import schedule_comparisons

from benchmark.protocol import check, hash_value
from scripts.value import execution_methods, probe_scores, probe_study
from scripts.value import work_results as work
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import SIDES
from scripts.value.robust_study import RESULTS, save
from scripts.value.schedule_replay import VERSION
from scripts.value.team import fresh

LEVELS = (0, 25, 50, 75, 100)
DRAWS = 20
CONTROLS = ("available", "exact", "mirror", "nearest", "field")
Cohort = tuple[work.Plan, list[Row]]


def cohorts(cases: list[Row]) -> list[Cohort]:
    trials = []
    for h in range(FOLDS):
        past = [probe_study._strip(q) for q in cases if q["fold"] != h and "workflow" in q]
        future = [probe_study._strip(q) for q in cases if q["fold"] == h and "workflow" in q]
        check({q["id"] for q in past}.isdisjoint(q["id"] for q in future), "Overlapping jobs")
        source = [{"workflow": r["workflow"], "revision": VERSION, "run_id": r["id"],
                   "signs": r["signs"], "role": r["role"]} for r in past]
        original = schedule_comparisons(source, limit=60)
        check(not original.restricted_workflows, "Unexpected restriction")
        for key, roles in original._seats:
            ids = tuple(q.run_id for q in original.teaching if q.workflow == key)
            history = [r for r in past if r["workflow"] == key]
            jobs = [r for r in future if r["workflow"] == key]
            trials.append((work.prepare(history, ids, roles), jobs))
    return trials


def lookup(
    rows: list[tuple[Row, str]], target: Row, mode: str,
) -> str | None:
    check(mode in ("exact", "mirror", "nearest"), "Unknown lookup")
    examples = [(s, w) for s, w in rows if set(s.values()) & {"lt", "gt"}]
    if mode != "exact":
        examples.extend((execution_methods.flip(s), execution_methods.REVERSE.get(w, w))
                        for s, w in examples.copy())
    if mode == "nearest":
        ranked = [(sum(target.get(k) == v for k, v in s.items()), w) for s, w in examples]
        best = max((pts for pts, _ in ranked), default=0)
        found = {w for points, w in ranked if best and points == best}
    else:
        found = {w for s, w in examples if s == target}
    return found.pop() if len(found) == 1 and found <= set(SIDES) else None


def _preview(result: work.Result, role: str, q: Row) -> str | None:
    if role not in result.roles:
        return None
    return result.proposal.preview(workflow=q["workflow"], revision=VERSION, signs=q["signs"])


def _controls(
    plan: work.Plan, record: work.Result, known: set[str], truth: dict[str, str], q: Row,
) -> Row:
    role, target = q["role"], q["signs"]
    lessons = [(plan.history[k]["signs"], truth[k]) for k in record.lessons]
    disclosed = [(plan.history[k]["signs"], truth[k]) for k in sorted(known.union(record.paid))]
    # A standalone program has the three examples but does not wait for the role checks.
    result: Row = {k: None for k in CONTROLS}
    if role in plan.roles and not record.conflicts:
        result["field"] = execution_methods.lookup(lessons, target, "field")
    if role in record.roles:
        if all(k in known for k in record.lessons) and all(
            k in known for k in record.checks if plan.history[k]["role"] == role
        ):
            result["available"] = _preview(record, role, q)
        for mode in ("exact", "mirror", "nearest"):
            result[mode] = lookup(disclosed, target, mode)
    return result


def _cost(record: work.Result, outcome: Counter[str]) -> None:
    extra = set(record.paid)
    outcome.update({
        "paid": len(extra), "teaching": len(extra.intersection(record.lessons)),
        "checks": len(extra.intersection(record.checks)),
        "reused": len(record.lessons) + len(record.checks) - len(extra),
        "conflicts": len(record.conflicts), "qualified": len(record.roles),
    })


def _score(choices: Row, expected: Row, truth: dict[str, str], original: Row) -> Row:
    stats = Counter(right=0, wrong=0, unsupported=0, mismatched=0, missing=0, extra=0)
    action = {}
    for k, answer in choices.items():
        if not answer:
            continue
        check(answer in SIDES, "Unexpected response")
        action[k] = answer
        stats["mismatched"] += answer != truth[k]
        if not expected[k]:
            stats["unsupported"] += 1
        elif answer == truth[k]:
            stats["right"] += 1
        else:
            stats["wrong"] += 1
    stats["missing"] = sum(action.get(k) != v for k, v in original.items())
    stats["extra"] = sum(k not in original for k in action)
    return {**stats, "trace": hash_value(action)}


def trial(
    plans: list[Cohort], expected: Row, truth: dict[str, str], original: Row, ready: set[str],
) -> Row:
    costs: dict[str, Counter[str]] = defaultdict(Counter)
    predictions = {k: {} for k in (*work.METHODS, *CONTROLS)}
    traces = []
    for plan, tasks in plans:
        known = ready.intersection(plan.history)
        records = {name: work.review(plan, name, known, truth) for name in work.METHODS}
        for name, record in records.items():
            _cost(record, costs[name])
            traces.append([name, record.lessons, record.checks, record.paid,
                           record.roles, record.conflicts, record.proposal.history_sha256])
        for q in tasks:
            options = _controls(plan, records["work"], known, truth, q)
            for name, r in records.items():
                options[name] = _preview(r, q["role"], q)
            for name, selection in options.items():
                check(q["id"] not in predictions[name], "Repeated task")
                predictions[name][q["id"]] = selection
    return {"costs": {k: dict(v) for k, v in costs.items()}, "assignments": hash_value(traces),
            "scores": {k: _score(v, expected, truth, original) for k, v in predictions.items()}}


def gates(groups: list[Row]) -> Row:
    counts = Counter()
    for record in groups:
        costs, scores = record["costs"], record["scores"]
        paid = costs["work"]["paid"]
        current = scores["work"]
        safe = not any(current[k] for k in ("wrong", "unsupported", "missing"))
        passed = safe and paid <= 142
        counts["preserve"] += safe
        counts["half"] += passed
        for baseline in ("cached", "gaps"):
            previous = costs[baseline]["paid"]
            counts[baseline] += safe and previous > 0 and 4 * paid <= 3 * previous
        for key in CONTROLS:
            other = scores[key]
            counts["better_" + key] += passed and current["right"] >= other["right"] + 10
            counts["risk_" + key] += (passed and current["right"] == other["right"]
                                      and other["unsupported"] >= 10)
    return dict(counts)


def run(read: probe_scores.Read) -> Row:
    raw, _, _, truth = probe_scores.validate(read)
    plans = cohorts(raw[WIKI])
    original = {k: v[-1]["action"] for fold in read("qualification")["receipts"].values()
                for k, v in fold["trace"].items() if v[-1]["action"]}
    expected = {q["id"]: q.get("expert") for q in raw[WIKI]}
    check(len(original) == 131 and all(expected[k] == truth[k] == v for k, v in original.items()),
          "Missing original outcomes")
    keys = {q["id"] for q in raw[WIKI] if "workflow" in q}
    samples = {str(level): [] for level in LEVELS}
    for i in range(DRAWS):
        rank = {k: int(hash_value(["work-results-1", i, k])[:8], 16) % 100 for k in keys}
        for level in LEVELS:
            rows = samples[str(level)]
            if i and level in (0, 100):
                continue  # identical availability
            ready = {k for k in keys if rank[k] < level}
            rows.append(trial(plans, expected, truth, original, ready))
    before = samples["0"][0]
    check(before["costs"]["cached"]["paid"] == 284
          and before["scores"]["cached"]["trace"] == hash_value(original),
          "Did not reproduce the original service")
    return {"samples": samples, "primary": gates(samples["50"])}


def replay(read: probe_scores.Read) -> Row:
    archive = read("work-results")
    check(run(read) == archive, "Different work reuse")
    return archive["primary"]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    folder = fresh(cli.parse_args().out)
    print("Work", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    result = run(read)
    save(folder / "work-results.json", result)
    print(result["primary"])


if __name__ == "__main__":
    main()
