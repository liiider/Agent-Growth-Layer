"""Audit a workflow's per-request document limits using the embedded SDK."""

from agent_growth.evidence import EvidenceBudget, review_budget

from benchmark.protocol import check, hash_value
from scripts.value.budgets import Hit, paired, stats
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit

ARMS = "BHDLI"


def _predictions(source: Row, data: list[Row], held: int):
    _, _, validation, _ = crossfit(held)
    check(len(data) == FOLDS and data[held]["model"] == source["models"][held * 2 + 1]["artifact"],
          "Wrong scoring model")
    selected = ((i, r) for i, r in enumerate(source["rows"]) if r["fold"] in (held, validation))
    for (idx, row), item in zip(selected, data[held]["scores"], strict=True):
        check(set(item) == {"S", "T"} and item["T"] == sorted(item["T"], reverse=True),
              "Different ranking order")
        yield idx, row, item


def _identity(name: str, model: str, fixed: str, arm: str) -> Row:
    return {"workflow": name, "revision": hash_value(["preview-1", name, model, fixed, arm])}


def observations(name: str, source: Row, plans: list[Row], data: list[Row], held: int) -> Row:
    _, _, validation, _ = crossfit(held)
    fixed = plans[held]["fixed"]
    records: Row = {"S": [], "T": []}
    for idx, row, scores in _predictions(source, data, held):
        if row["fold"] != validation:
            continue
        original = [p for p in row["positions"][fixed] if p <= 5]
        learned = [p for p in row["calibration_team"] if p <= 5]
        for arm, hits in (("S", original), ("T", learned)):
            records[arm].append({
                **_identity(name, data[held]["model"], fixed, arm), "required": row["needed"],
                "scores": scores[arm], "hits": hits, "reference_hits": len(original),
                "run_id": hash_value([name, idx]),
            })
    return records


def decide(name: str, source: Row, plans: list[Row], data: list[Row], held: int) -> Row:
    records = observations(name, source, plans, data, held)
    return {k: review_budget(v, min_gain_bps=0 if k == "S" else 200).model_dump()
            for k, v in records.items()}


def _limits(
    name: str, model: str, fixed: str, rules: dict[str, EvidenceBudget], scores: Row,
) -> Row:
    proposal = {k: rules[k].preview(**_identity(name, model, fixed, k), scores=scores[k])
                for k in ("S", "T")}
    b = len(scores["S"])
    k = b if proposal["T"] is None else proposal["T"]
    check(proposal["S"] is not None, "Fixed list not reproducible")
    return {"team": proposal["T"] is not None, "B": b, "H": proposal["S"], "D": k,
            "L": min(k, b), "I": min(k, len(scores["T"]))}


def _outcome(row: Row, fixed: str, limits: Row, arm: str) -> Hit:
    source = {"I": "personal", "D": "team" if limits["team"] else fixed}.get(arm, fixed)
    k = limits[arm]
    found = sum(r <= k for r in row["positions"][source])
    return found, row["needed"], k


def assess(name: str, source: Row, plans: list[Row], data: list[Row]) -> tuple[Row, list[Row]]:
    jobs: list[Row] = [{} for _ in source["rows"]]
    controls = []
    outcomes: dict[str, list[Hit]] = {key: [] for key in ARMS}
    for held in range(FOLDS):
        permission = decide(name, source, plans, data, held)
        controls.append(permission)
        rules = {k: EvidenceBudget.model_validate(v) for k, v in permission.items()}
        fixed = plans[held]["fixed"]
        for i, row, scores in _predictions(source, data, held):
            if row["fold"] == held:
                job = _limits(name, data[held]["model"], fixed, rules, scores)
                jobs[i] = job
                for key in ARMS:
                    outcomes[key].append(_outcome(row, fixed, job, key))
    check(all(jobs), "Missing held predictions")
    quality = {key: stats(ranks) for key, ranks in outcomes.items()}
    return {
        "policy": controls, "n": len(jobs), "using_team": sum(x["team"] for x in jobs),
        "arms": quality,
        "vs": {k: paired(v, outcomes["D"]) for k, v in outcomes.items() if k != "D"},
        "preserved": {k: all(quality["D"][m] >= quality[k][m] for m in ("all", "recall"))
                      for k in "BH"},
    }, jobs
