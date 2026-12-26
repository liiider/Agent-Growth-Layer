"""Audit the feedback used in a limited-review cohort and pin a final public QA sample."""

import argparse
import json
import re
from pathlib import Path
from time import perf_counter_ns

from agent_growth import GrowthEngine

from benchmark.protocol import check, hash_value
from scripts.value import amend, effect_study, review_queue, review_study
from scripts.value.answer_sources import prepare
from scripts.value.budgets import link
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry, learn
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

NAME = "2wikimultihopqa"
COUNT = 200
OFFSET = 600


def validate_release(row: Row, count: int) -> None:
    check(type(row["used"]) is int and row["used"] == count > 0
          and type(row["check_us"]) is int and row["check_us"] > 0
          and bool(re.fullmatch("[a-f0-9]{64}", row["artifact"]))
          and row["current"] is True and row["unauthorized_blocked"] is True
          and row["quarantine_blocked"] is True and row["affected"] == [row["artifact"]],
          "Unsafe or missing dependency evidence")


def isolate(engine: GrowthEngine, held: int, revision: str, dependencies: list[Row]) -> Row:
    scope = {"agent_id": "sim_sources", "domain": NAME, "intent": f"fixed-{held}"}
    engine.confirmations(**scope).register_artifact(revision, dependencies=dependencies)
    reader = GrowthEngine(engine.database).confirmations(**scope)
    start = perf_counter_ns()
    allowed = reader.artifact_current(revision, dependencies=dependencies)
    duration = elapsed(start)
    first, *rest = dependencies
    restricted = [{**first, "authorized": list(first["receipt"].shown)}, *rest]
    denied = not reader.artifact_current(revision, dependencies=restricted)
    key = first["label"].cognition_id
    # Same idempotency key as the end-of-run retraction of all temporary approvals.
    engine.review(object_type="cognition", object_id=key, reviewer="sim_owner",
                  decision="quarantine", event_id="stop-" + first["receipt"].run_id)
    record = {
        "artifact": revision, "current": allowed, "unauthorized_blocked": denied,
        "quarantine_blocked": not reader.artifact_current(revision, dependencies=dependencies),
        "affected": list(reader.affected_artifacts(key)), "used": len(dependencies),
        "check_us": duration,
    }
    validate_release(record, len(dependencies))
    return record


def restore(
    entries: list[Entry], plans: list[Row], trial: Row, engine: GrowthEngine,
) -> tuple[list[dict[str, list[int]]], list[Row]]:
    ranks: list[dict[str, list[int]]] = [{} for _ in entries]
    audits = []
    for held in range(FOLDS):
        field = plans[held]["fixed"]
        _, workers, _, _ = crossfit(held)
        history = [r for r in entries if r.fold in workers]
        observed = review_queue.reviewable(history, field)
        original = trial["log"][held]
        replacements = {"visible": {}}
        for arm, offers in review_queue.build(observed, field, workers).items():
            edits, evidence = review_queue.evaluate(history, field, offers)
            check(evidence == original["groups"][arm], "Different review queue")
            replacements[arm] = edits
        uses: list[Row] = []
        reviewed, proofs, retire = amend.reviewed(
            engine, NAME, held, "fixed", field, history, replacements["shown"], dependencies=uses,
        )
        check(reviewed == replacements["shown"], "Incomplete permission")
        replacements["shown"] = reviewed
        indices = [i for i, row in enumerate(entries) if row.fold == held]
        artifacts = {}
        for arm, label in (("visible", "P"), ("gap", "R"), ("shown", "T")):
            additions = replacements[arm]
            train = [Entry(item.pool, frozenset([additions[i]]), item.fold)
                     if i in additions else item for i, item in observed.items()]
            orders, report = learn(train, [entries[i].pool for i in indices])
            artifacts[arm] = report["artifact"]
            for i, order in zip(indices, orders, strict=True):
                hits = [j for j, value in enumerate(order, 1) if value in entries[i].gold]
                check(hits == trial["positions"][i][arm] and set(order) <= set(entries[i].pool.ids),
                      "Changed positions or candidates")
                ranks[i][label] = order
        # The last predictions were produced from authorized labels. Never persist the model.
        release = isolate(engine, held, artifacts["shown"], uses)
        audits.append({"release": release, "proofs": proofs, "retired": retire()})
        print(held, "all positions restored and approvals withdrawn", flush=True)
    return ranks, audits


def capture(root: Path, folder: Path, ranking: Row, prior: Row) -> Row:
    entries = load_inputs(root, NAME, json.loads(BASELINE.read_bytes())["datasets"][NAME])
    plans = ranking["summary"][NAME]["selection"]
    engine = GrowthEngine(folder / "run.db")
    ranks, reviews = restore(entries, plans, prior["studies"][NAME], engine)
    initial, refs, _ = prepare(root, NAME, entries, ranks, plans, offset=OFFSET, count=COUNT)
    links = link(root, NAME, ranking, offset=OFFSET, count=COUNT)
    items = []
    for record, item in zip(links, initial, strict=True):
        check(record["id"] == item["id"], "Unexpected short-answer sample")
        row = {"id": item["id"], "question": item["question"]}
        for field in ("passages", "clipped"):
            row[field] = {"S": item[field]["R"], "V": item[field]["P"], "M": item[field]["T"]}
        items.append(row)
    save(folder / f"{NAME}-inputs.json", items)
    save(folder / f"{NAME}-references.json", refs)
    return {"reviews": reviews, "links": links, "inputs": hash_value(items),
            "references": hash_value(refs)}


def replay(data: Row, original: Row, prior: Row) -> Row:
    check(data["protocol"] == "queue-inputs-1" and data["prior"] == hash_value(prior)
          and set(data["studies"]) == {NAME}, "Wrong review sample")
    study = data["studies"][NAME]
    previous = prior["studies"][NAME]
    check(len(study["reviews"]) == FOLDS and all(re.fullmatch("[a-f0-9]{64}", study[k])
                                                   for k in ("inputs", "references")),
          "Missing releases or sample digests")
    for new, old in zip(study["reviews"], previous["log"], strict=True):
        validate_release(new["release"], len(old["proofs"]))
        check(len(new["proofs"]) == new["retired"] == old["retired"], "Missing withdrawal")
        for a, b in zip(new["proofs"], old["proofs"], strict=True):
            check(a["fingerprint"] == b["fingerprint"] and a["missed"] is True
                  and a["blocked"] is True and bool(a["event"]) and bool(a["review"]),
                  "Different reviewed source")
    earlier = json.loads((RESULTS / "budgets.json").read_bytes())["link"][NAME]
    for key in ("adaptive", "effect"):
        earlier += json.loads((RESULTS / f"{key}.json").read_bytes())["studies"][NAME]["links"]
    cases = effect_study.cases(
        study["links"], COUNT, earlier, original["studies"][NAME]["rows"],
        original["summary"][NAME]["selection"], previous["positions"], offset=OFFSET, review=True,
    )
    return {NAME: cases}


def inputs() -> tuple[Row, Row]:
    original, fixed = effect_study.inputs()
    prior = json.loads((RESULTS / "review.json").read_bytes())
    check(review_study.replay(prior, original, fixed) == prior["summary"], "Changed review trial")
    return original, prior


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original, prior = inputs()
    if args.replay:
        data = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        study = capture(args.root, folder, original, prior)
        data = {"protocol": "queue-inputs-1", "prior": hash_value(prior), "studies": {NAME: study}}
        data["summary"] = replay(data, original, prior)
        save(folder / "queue.json", data)
    result = replay(data, original, prior)
    check(result == data["summary"], "Different coverage")
    print(NAME, len(result[NAME]), {k: sum(v[k] for v in result[NAME]) for k in "SVM"})


if __name__ == "__main__":
    main()
