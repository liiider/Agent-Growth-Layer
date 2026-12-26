"""Replay ordinary outcomes with one vote per case. No model changes or extra exam."""

from collections import Counter
from collections.abc import Callable
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import positive_study, projection
from scripts.value import projection_scores as compare
from scripts.value.decisions import Row
from scripts.value.evidence import crossfit
from scripts.value.execution_methods import REVERSE, flip
from scripts.value.positive_inputs import WIKI
from scripts.value.procedures import SIDES
from scripts.value.team import elapsed

Read = Callable[[str], Row]
NAME = {"memory": "positive", "articles": "projection"}
FIELD = {"start": "own.first", "end": "own.second", "span": "own.difference"}


def _majority(winners: list[str]) -> str | None:
    counts = Counter(winners)
    return next((s for s in SIDES if counts[s] * 2 > len(winners)), None)


def returned(past: list[Row], signs: Row, hits: list[str]) -> str | None:
    if hash_value(signs) not in hits:
        return None
    return _majority([r["winner"] for r in past if r["signs"] == signs])


def vote(past: list[Row], signs: Row, mode: str) -> str | None:
    check(mode in ("E", "R"), "Unknown lookup")

    def points(row: Row) -> int:
        if mode == "E":
            return int(row == signs)
        return sum(signs.get(k) == v for k, v in row.items())

    best = 0
    winners = []
    for row in past:
        old = row["signs"]
        normal, mirror = points(old), points(flip(old))
        if normal == mirror or max(normal, mirror) < best:
            continue
        if max(normal, mirror) > best:
            winners = []
            best = max(normal, mirror)
        side = row["winner"]
        winners.append(side if normal > mirror else REVERSE.get(side, side))
    return _majority(winners)


def policy(past: list[Row], signs: Row) -> str | None:
    """Fit only on earlier outcomes. Bind the current values after selecting the operation."""
    def translate(values: Row) -> Row:
        return {FIELD[k]: v for k, v in values.items()}

    history = [{"workflow": "same", "signs": translate(q["signs"]), "winner": q["winner"]}
               for q in past]
    chosen = projection.plan(history, "same")
    return projection.decide(chosen, translate(signs))


def derive(cases: list[Row], grades: Row, saved: Row | None = None) -> Row:
    keys = {r["id"] for r in cases}
    check(keys == grades.keys() and len(cases) == len(keys)
          and (saved is None or keys == saved.keys()), "Invalid vote population")
    decisions = {}
    for held in {r["fold"] for r in cases}:
        _, prior, _, _ = crossfit(held)
        labels = {q["id"]: grades[q["id"]]["winner"] for q in cases if q["fold"] in prior}
        history = projection.past(held, cases, labels)
        for task in (r for r in cases if r["fold"] == held):
            key, signs = task["id"], task["signs"]
            past = [q for q in history if q["workflow"] == task["workflow"]]
            side, costs = {}, {}
            for mode in ("E", "R"):
                start = perf_counter_ns()
                side[mode] = vote(past, signs, mode)
                costs[mode] = elapsed(start)
            if "hits" in task:
                start = perf_counter_ns()
                side["B"] = returned(past, signs, task["hits"])
                costs["B"] = elapsed(start)
                start = perf_counter_ns()
                side["P"] = policy(past, signs)
                costs["P"] = elapsed(start)
            else:
                side["P"] = task["decisions"]["G"]
            if saved is not None:
                stored = saved[key]
                check(stored["side"] == side and stored["us"].keys() == costs.keys()
                      and all(type(x) is int and x > 0 for x in stored["us"].values()),
                      "Stored timing or predicted side changed")
                costs = stored["us"]
            decisions[key] = {"side": side, "us": costs}
    return decisions


def apply(arm: str, task: Row, decision: Row, marks: Row, baseline: Row) -> Row:
    charge = 0
    for method in {"V": "PR", "J": "RP"}.get(arm, arm):
        charge += decision["us"].get(method, 0)
        if "probes" in task:
            charge += task["probes"]["G" if method == "P" else "N"]["elapsed_us"]
        side = decision["side"][method]
        if side:
            return {
                **marks[side], "id": baseline["id"], "arm": arm, "direct": True,
                "elapsed_us": (charge + task.get("extract_us", 0)
                               + (task["search_us"] if arm == "B" else 0)),
                "prompt_sha256": hash_value([arm, side]), "input_tokens": 0, "output_tokens": 0,
                "passages": 0, "finish": "stop",
            }
    # The fallback already includes the extraction and (where used) Mem0 retrieval.
    return {**baseline, "arm": arm, "direct": False, "elapsed_us": charge + baseline["elapsed_us"]}


def controls(kind: str, read: Read) -> tuple[Row, int]:
    if kind == "memory":
        plan, run = read("positive-inputs"), read("positive")
        pairs = positive_study.paired(plan["rows"], run["grades"], run["calls"])
        return ({k: [p[k] for p in pairs] for k in "MFGLNTA"},
                sum(r["write_read_us"] for r in plan["folds"].values()))
    plan, run = read("projection-inputs"), read("projection")
    base = compare._baseline(plan, run, read(WIKI + "-context"))
    cases = plan["rows"]
    items = [base[q["id"]] for q in cases]
    return {"M": items, **{
        k: [compare.apply(q, k, run["grades"][q["id"]], model)
            for q, model in zip(cases, items, strict=True)] for k in "LNDA"
    }}, 0


def evaluate(kind: str, read: Read, state: Row) -> tuple[Row, Row]:
    cases = read(NAME[kind] + "-inputs")["rows"]
    marks = read(NAME[kind])["grades"]
    versions, setup = controls(kind, read)
    methods = "PERJV" + ("B" if kind == "memory" else "")
    for k in methods:
        versions[k] = [
            apply(k, case, state[case["id"]], marks[case["id"]]["marks"], base)
            for case, base in zip(cases, versions["M"], strict=True)
        ]
    totals = {k: compare.summarize(v) for k, v in versions.items()}
    groups = [q["fold"] for q in cases]
    pairs = {}
    for k, records in versions.items():
        if k == "V":
            continue
        pair = compare._vs(records, versions["V"], groups)
        before = totals[k]["elapsed_us"] + (0 if k in "FA" else setup)
        new = totals["V"]["elapsed_us"] + setup
        pair["with_setup"] = 1 - new / before
        pairs[k] = pair
    result = {
        "arms": totals, "vs": pairs, "setup_us": setup,
        "primary": pairs["N"]["passed"],
        "combination": all(pairs[k]["passed"] for k in "ERP"),
    }
    return result, versions


def build(kind: str, read: Read, saved: Row | None = None) -> tuple[Row, Row]:
    parent = NAME[kind]
    plan, run = read(parent + "-inputs"), read(parent)
    check(run["study"] == hash_value(plan), "Vote study source changed")
    state = derive(plan["rows"], run["grades"], saved["choices"] if saved is not None else None)
    summary, results = evaluate(kind, read, state)
    payload = {"protocol": "case-votes-1", "kind": kind, "reader": hash_value(run),
               "choices": state, "summary": summary}
    check(saved is None or hash_value(payload) == hash_value(saved), "Unmatched vote replay")
    return payload, results


def replay(read: Read) -> Row:
    base = compare._baseline(read("projection-inputs"), read("projection"), read(WIKI + "-context"))
    ids = read(WIKI + "-reading")["keys"]
    groups = [r["fold"] for r in read("ranking")["studies"][WIKI]["rows"]]
    distribution = dict(zip(ids, groups, strict=True))
    cohorts = [distribution[k] for k in base]
    reports = {}
    for kind in NAME:
        payload, versions = build(kind, read, read("votes-" + kind))
        whole = {}
        for k, subset in versions.items():
            updates = {r["id"]: r for r in subset}
            check(updates.keys() <= base.keys() and len(updates) == len(subset),
                  "Unmatched vote task")
            whole[k] = [updates.get(key, old) for key, old in base.items()]
        whole["five"] = list(base.values())
        reports[kind] = {
            **payload["summary"],
            "whole": {k: compare.summarize(rows) for k, rows in whole.items()},
            "full_vs": {k: compare._vs(whole[k], whole["V"], cohorts)
                        for k in ("N", "R", "A", "five")},
        }
    return reports
