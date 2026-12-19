"""Recount one-task-at-a-time choices, including history costs and the full workload."""

from collections import Counter

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answers, bridge, bridge_run, votes
from scripts.value import projection_scores as compare
from scripts.value.decisions import Row
from scripts.value.positive_inputs import WIKI

METHODS = "BFPLKC"


def expand(info: Row, label: Row, choices: Row, options: Row) -> Row:
    result = {}
    for arm in METHODS:
        route = choices["actions"].get(arm, arm)
        raw = options[route]
        charge = 0
        if arm in "CLK":
            charge += info["link_us"]
        if arm in "CK":
            charge += info["term_us"] + label["us"] + choices["us"][arm]
        result[arm] = {
            **raw, "arm": arm, "route": route, "present": route in label["hits"],
            "elapsed_us": raw["elapsed_us"] + charge, "extra": charge,
        }
    return result


def short_vs(before: list[Row], after: list[Row], groups: list[int]) -> Row:
    pair = compare._vs(before, after, groups)
    a, b = compare.summarize(before), compare.summarize(after)
    enough = b["em"] + 1e-12 >= a["em"] + 0.15 and b["input_tokens"] <= a["input_tokens"]
    saved = b["em"] >= a["em"] and pair["saved_input"] >= .5 and pair["saved_time"] >= .5
    pair["passed"] = ((enough or saved) and b["f1"] >= a["f1"]
                      and sum(d >= 0 for d in pair["folds"]) >= 4)
    return pair


def whole(base: Row, folds: Row, operations: Row, reduced: Row) -> Row:
    versions = {"B": list(base.values())}
    for action in "RV":
        for arm in METHODS:
            batch = operations[action] + reduced[arm]
            mapped = {r["id"]: r for r in batch}
            check(len(batch) == len(base) and mapped.keys() == base.keys(),
                  "Altered coverage of complete workload")
            versions[action + arm] = [mapped[key] for key in base]
    groups = [folds[key] for key in base]
    against = {k: compare._vs(v, versions["VC"], groups)
               for k, v in versions.items() if k != "VC"}
    return {
        "arms": {k: compare.summarize(v) for k, v in versions.items()}, "vs": against,
        "primary": against["B"]["passed"],
        "architecture": all(against[k]["passed"] for k in ("B", "RB", "RF", "RP", "RL", "RK")),
    }


def _assert_tag(q: Row, label: Row) -> None:
    hits = label["hits"]
    check(type(label["us"]) is int and label["us"] > 0 and type(label["boolean"]) is bool
          and hits == [k for k in "BPFL" if k in hits] and (not hits or "B" in hits)
          and ("F" not in hits or "P" in hits) and (not label["boolean"] or not hits),
          "Invalid outcome evidence")
    if q["prompts"]["L"] == q["prompts"]["P"]:
        check(("P" in hits) == ("L" in hits), "Changed evidence for identical input")


def _assert_input(row: Row, base: Row, folds: Row) -> None:
    key, path = row["id"], row["link"]
    amounts = row["bytes"]
    check(row["fold"] == folds[key] and base[key]["prompt_sha256"] == row["prompts"]["B"]
          and all(type(row[n]) is int and row[n] > 0 for n in ("link_us", "term_us"))
          and 0 < amounts["F"] < amounts["P"] < amounts["B"] and 0 < amounts["L"] < amounts["B"]
          and (not path or (len(set(path)) == len(path) == 2 and set(path) <= set(range(5))))
          and (path or row["prompts"]["L"] == row["prompts"]["P"])
          and row["terms"] == sorted(set(row["terms"])), "Changed context or preparation")


def _models(plan: Row, raw: Row, original: Row, base: Row, folds: Row) -> Row:
    existing = {r["id"]: r for r in original["rows"] if r["arm"] == "P"}
    reuse = set(plan["reuse"])
    current = {r["id"]: r for r in plan["rows"]}
    check(reuse == current.keys() & existing.keys()
          and len(raw["rows"]) == plan["calls"] and current.keys() == raw["tags"].keys(),
          "Unmatched current and earlier readings")
    grouped = {key: {"B": base[key]} for key in current}
    for key in reuse:
        grouped[key]["P"] = existing[key]
    sequence = [(q["id"], k) for q in plan["rows"]
                for k in bridge_run.order(q["id"], reuse, q["prompts"])]
    for (key, arm), call in zip(sequence, raw["rows"], strict=True):
        check(key == call["id"] and arm == call["arm"], "Changed task order")
        grouped[key][arm] = call
    for key, q in current.items():
        _assert_input(q, base, folds)
        _assert_tag(q, raw["tags"][key])
        calls = grouped[key]
        calls.setdefault("L", calls["P"])
        for arm in "BFPL":
            answer_scoring.verify(calls[arm], with_clips=False)
            check(calls[arm]["prompt_sha256"] == q["prompts"][arm]
                  and calls[arm]["passages"] == {"B": 5, "F": 1}.get(arm, 2),
                  "Input or length mismatch")
    return grouped


def _report(arm: list[Row]) -> Row:
    supported = [r for r in arm if r["present"]]
    return {
        **compare.summarize(arm), "routes": dict(Counter(r["route"] for r in arm)),
        "present": len(supported), "hit_correct": sum(r["exact"] for r in supported),
        "extra_us": sum(r["extra"] for r in arm),
    }


def replay(read: votes.Read) -> Row:
    plan, raw = read("bridge-inputs"), read("bridge")
    parent = read("projection-inputs")
    original = read(WIKI + "-context")
    base = compare._baseline(parent, read("projection"), original)
    keys = read(WIKI + "-reading")["keys"]
    cohorts = [r["fold"] for r in read("ranking")["studies"][WIKI]["rows"]]
    folds = dict(zip(keys, cohorts, strict=True))
    covered = {r["id"] for r in parent["rows"]}
    check(plan["protocol"] == bridge.STUDY and plan["parent"] == hash_value(parent)
          and raw["study"] == hash_value(plan) and plan["reader"] == answers.META
          and [q["id"] for q in plan["rows"]] == sorted(base.keys() - covered)
          and len(plan["rows"]) == 647 and len(covered) == 353, "Different cohort or protocol")
    grouped = _models(plan, raw, original, base, folds)
    tasks = [{**q, "hits": raw["tags"][q["id"]]["hits"]} for q in plan["rows"]]
    actions = bridge.decisions(tasks, raw["policy"])
    groups = [r["fold"] for r in tasks]
    short = {k: [] for k in METHODS}
    for q in tasks:
        key = q["id"]
        options = expand(q, raw["tags"][key], actions[key], grouped[key])
        for arm in METHODS:
            short[arm].append(options[arm])
    vs = {k: short_vs(v, short["C"], groups) for k, v in short.items() if k != "C"}
    _, ops = votes.build("articles", read, read("votes-articles"))
    return {
        "calls": len(raw["rows"]), "linked": sum(bool(t["link"]) for t in tasks),
        "boolean": sum(v["boolean"] for v in raw["tags"].values()),
        "eligible": sum(bool(t["hits"]) for t in tasks),
        "arms": {k: _report(v) for k, v in short.items()}, "vs": vs,
        "against_base": {k: short_vs(short["B"], short[k], groups) for k in "FPLK"},
        "primary": vs["B"]["passed"], "learned": all(s["passed"] for s in vs.values()),
        "whole": whole(base, folds, ops, short),
    }
