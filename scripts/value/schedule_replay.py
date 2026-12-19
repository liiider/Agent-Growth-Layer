"""Compare SDK selection, paid cases, explanations and every action to the frozen study."""

from collections import defaultdict

from agent_growth.comparison_review import ComparisonFinding, schedule_comparisons

from benchmark.protocol import check, hash_value
from scripts.value import (
    allocation_study,
    partition,
    probe_scores,
    probes,
    spending,
    spending_study,
)
from scripts.value import probe_study as study
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI

VERSION = hash_value(["public-policy-comparison", "corrected-dates"])


def _action(finding: ComparisonFinding | None, case: Row) -> str | None:
    if not finding or case["role"] not in finding.roles:
        return None
    return finding.proposal.preview(workflow=case["workflow"], revision=VERSION,
                                    signs=case["signs"])


def compare(
    past: list[Row], tasks: list[Row], limit: int, truth: dict[str, str], grades: Row,
    experiment: spending_study.Rated,
) -> tuple[Row, int, str]:
    check({q["id"] for q in past}.isdisjoint(q["id"] for q in tasks), "Recipient leakage")
    source = [{"workflow": r["workflow"], "revision": VERSION, "run_id": r["id"],
               "signs": r["signs"], "role": r["role"]} for r in past if "workflow" in r]
    plan = schedule_comparisons(source, limit=limit)
    teaching = [q.answer(truth[q.run_id]) for q in plan.teaching]
    tests = plan.exams(source, teaching)
    labels = [q.answer(truth[q.run_id]) for q in tests]
    results = plan.assess(source, teaching, labels)
    by_flow = {r.proposal.workflow: r for r in results}
    active = {r.proposal.workflow: r.roles for r in results if r.roles}

    order, method, budget = experiment
    rules, costs, logged = spending.book(order, method, budget, truth, grades)
    check(not plan.restricted_workflows and costs["reserve"] == plan.reserved
          and costs["lessons"] == len(teaching) and costs["checks"] == len(tests)
          and active == {key: tuple(rule["roles"]) for key, rule in rules.items()},
          "Changed coverage or role requirements")
    chosen = [k for (_, entries), roles in zip(order, budget[1], strict=True)
              if roles for k in entries[method]]
    check(chosen == [q.run_id for q in plan.teaching], "Different teaching records")
    expected = ops._fit(probes.learn(past, chosen, truth.__getitem__))
    check(expected.keys() == by_flow.keys() and all(
        expected[k].operations == by_flow[k].proposal.operations for k in expected
    ), "Different field or direction")
    observed: dict[str, list[str]] = defaultdict(list)
    for q in (*plan.teaching, *tests):
        observed[q.workflow].append(q.run_id)
    trace = [v for group in observed.values() for v in group]
    check(hash_value([budget, trace, rules]) == logged, "Different exam cases")
    decisions = {q["id"]: _action(by_flow.get(q.get("workflow", "")), q) for q in tasks}
    check(decisions == allocation_study.serve(rules, tasks, method), "Wrong handover")
    return decisions, costs["total"], hash_value([plan.snapshot, logged, decisions])


def sample(read: probe_scores.Read, draw: int) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    index = spending_study._groups(cases, draw)
    results: Row = defaultdict(dict)
    costs, evidence = defaultdict(list), defaultdict(list)
    for fold in range(FOLDS):
        pool = [study._strip(q) for q in cases if index[q["id"]] != fold]
        tasks = [study._strip(q) for q in cases if index[q["id"]] == fold]
        arms = spending_study.assignments(pool)
        for n in spending_study.BUDGETS:
            answers, paid, signature = compare(
                pool, tasks, n, truth, grades[WIKI], arms[n]["greedy"],
            )
            results[str(n)].update(answers)
            costs[str(n)].append(paid)
            evidence[str(n)].append(signature)
    locked = read("spending")["runs"][draw + 1]["stats"]
    summary = {}
    for k, items in results.items():
        stored = locked["greedy." + k]
        direct = probe_scores.direct(cases, items, truth)
        check(stored["paid"] == costs[k] and all(stored[f] == v for f, v in direct.items()),
              "Different from published prices or suggestions")
        summary[k] = {
            "right": direct["correct"], "wrong": direct["wrong"], "cost": sum(costs[k]),
            "count": direct["n"], "checks": hash_value(evidence[k]),
        }
    return summary


def replay(read: probe_scores.Read) -> Row:
    reports = [sample(read, i) for i in range(-1, partition.DRAWS)]
    return {"original": reports[0], "draws": len(reports),
            "schedules": sum(len(v) * FOLDS for v in reports), "output": hash_value(reports),
            "cases": sum(r["count"] for g in reports for r in g.values())}
