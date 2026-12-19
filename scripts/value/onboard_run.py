"""Dry replay and real isolated book checks. Every reviewer is simulated."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import onboarding, probe_scores, service_book, service_scoring
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.probe_study import SEEDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import ROLES
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh


def enough(method: Row, original: Row, queries: int, baseline: int) -> bool:
    return (method["correct"] >= original["correct"] and method["wrong"] <= original["wrong"]
            and all(sum(method["roles"][k]) >= 5 for k in ROLES) and 10 * queries <= 7 * baseline)


def expect(cases: list[Row], rules: Row, proof: Row) -> tuple[Row, Row]:
    check(proof.keys() == rules.keys(), "Missing audit receipt")
    log: Row = {}
    receipts = {k: {"unknown": [], "suggested": []} for k in rules}
    for q in cases:
        key = q.get("workflow")
        result: list[str | None] = [None, None, None]
        if key in rules:
            actual = onboarding.choice(rules, q)
            if q["role"] in rules[key]["roles"]:
                result = [actual, "matched" if actual else "unknown", proof[key]["revision"]]
                receipts[key]["suggested" if actual else "unknown"].append(q["id"])
            else:
                result[1] = "restricted"
        log[q["id"]] = result
    return log, receipts


def _live(folder: Path, entries: list[Row], rules: Row, held: int) -> Row:
    db = folder / f"role-{held}.db"
    check(not db.exists(), "Use a new isolated database")
    simulated: dict[str, service_book.Active] = {}
    trace, proofs = {}, {}
    try:
        for key, spec in rules.items():
            simulated[key] = service_book.publish(db, key, spec)
        for q in entries:
            key = q.get("workflow")
            if key in simulated:
                res = simulated[key].suggest(q["id"], q["role"], q["signs"])
                trace[q["id"]] = [res.action, res.reason, res.revision]
            else:
                trace[q["id"]] = [None, None, None]
    finally:
        for key, active in simulated.items():
            proofs[key] = service_book.retire(active)
    return {"trace": trace, "proof": proofs}


def _audit(entries: list[Row], rules: Row, evidence: Row) -> None:
    log, receipts = expect(entries, rules, evidence["proof"])
    check(evidence["trace"] == log, "Different SDK role, advice, or revision")
    service_scoring._audit(evidence["proof"], rules, receipts)


def run(
    read: probe_scores.Read, folder: Path | None = None, prior: Row | None = None,
) -> tuple[Row, Row]:
    raw, _, grades, truth = probe_scores.validate(read)
    records = {}
    output = {}
    live = {}
    for seed in SEEDS:
        costs: dict[str, Counter[str]] = {k: Counter() for k in onboarding.ARMS}
        forecasts: Row = {k: {} for k in onboarding.ARMS}
        audit = []
        for held in range(FOLDS):
            books, counts, choices, entries = onboarding.trial(raw[WIKI], truth, grades[WIKI],
                                                              held, seed)
            if seed == 0 and (folder is not None or prior is not None):
                if folder is not None:
                    live[str(held)] = _live(folder, entries, books["D"], held)
                    print("Completed fold", held, flush=True)
                elif prior is not None:
                    live[str(held)] = prior[str(held)]
                _audit(entries, books["D"], live[str(held)])
            audit.append(hash_value([books, counts, choices]))
            for key in onboarding.ARMS:
                costs[key].update(counts[key])
                forecasts[key].update(choices[key])
        scores = {k: probe_scores.direct(raw[WIKI], g, truth) for k, g in forecasts.items()}
        tests = enough(scores["D"], scores["A"], costs["D"]["total"], costs["A"]["total"])
        records[str(seed)] = {"locks": audit, "costs": costs, "results": scores, "passed": tests}
        if seed == 0:
            output = forecasts
    return {"source": hash_value(grades), "summary": records, "receipts": live}, output


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Handover", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    record, _ = run(read, folder)
    save(folder / "onboarding.json", record)


if __name__ == "__main__":
    main()
