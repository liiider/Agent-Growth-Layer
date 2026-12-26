"""Feed the public evidence experiment through the real, local review queue."""

import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from agent_growth import GrowthEngine
from agent_growth.confirmations import EvidenceInbox, ReviewedSource, Shortlist

from benchmark.protocol import check, hash_value
from scripts.value import review_audit, review_queue
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.queue_study import NAME, inputs
from scripts.value.ranking import Entry, learn
from scripts.value.robust_study import save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs


def identifier(doc: int) -> str:
    return f"{doc:012d}"


def _approve(
    worker: EvidenceInbox, owner: EvidenceInbox, receipt: Shortlist, key: int, reason: str,
) -> ReviewedSource:
    ref = f"{receipt.run_id}-{reason}"
    note = worker.confirm(receipt, actor=receipt.actor, source=identifier(key), evidence=ref)
    review = owner.approve(receipt, note, reviewer="sim_owner", event_id=f"review-{ref}")
    verified = owner.approved(receipt, authorized=list(receipt.candidates))
    label, = [v for v in verified if v.review_id == review]
    check(label.missed == (reason == "extra") and label.source == identifier(key),
          "Different confirmation")
    return label


def _tasks(history: review_queue.History, field: str, workers: tuple[int, ...],
           receipts: dict[int, Shortlist]) -> list[Row]:
    tasks = []
    for worker in workers:
        training = [review_queue._shown(r, field) for r in history.values() if r.fold != worker]
        indices = [i for i, r in history.items() if r.fold == worker]
        scores: list[dict[int, int]] = []
        _, model = learn(training, [history[i].pool for i in indices], scores_out=scores)
        for i, values in zip(indices, scores, strict=True):
            tasks.append({
                "receipt": receipts[i], "model": model["artifact"],
                "trained_by": [f"sim_worker_{n}" for n in workers if n != worker],
                "scores": {identifier(k): v for k, v in values.items()},
                "authorized": list(receipts[i].candidates),
            })
    return tasks


def selections(original: list[Row], actual: list[Row]) -> int:
    check(len(original) == len(actual) == len({v["i"] for v in actual}) > 0, "Bad queue length")
    old = {r["i"]: r for r in original}
    floor = min(r["priority"] for r in original)
    common = 0
    for row in actual:
        prior = old.get(row["i"])
        if prior is None:
            check(row["priority"] == floor, "Non-tied replacement")
        else:
            check(prior["choice"] == row["choice"] and prior["priority"] == row["priority"],
                  "Changed document")
            common += 1
    check(sorted(r["priority"] for r in original) == sorted(r["priority"] for r in actual),
          "Selected scores changed")
    return common


def _run(
    folder: Path, held: int, past: list[Entry], field: str, workers: tuple[int, ...],
    targets: list[Entry], original: Row,
) -> tuple[list[list[int]], Row]:
    engine = GrowthEngine(folder / f"history-{held}.db")
    scope = {"agent_id": "sim_queue", "domain": NAME, "intent": f"lookup-{held}"}
    inbox = engine.confirmations(**scope)
    owner = GrowthEngine(engine.database).confirmations(**scope)
    observed = review_queue.reviewable(past, field)
    receipts, approved = {}, {}
    releases: list[ReviewedSource] = []
    for n, (index, row) in enumerate(observed.items(), 1):
        record = inbox.record(
            run_id=f"work-{index}", actor=f"sim_worker_{row.fold}", role=f"role_{row.fold % 2}",
            revision=hash_value([NAME, field, held]),
            candidates=[identifier(k) for k in row.pool.ids],
            shown=[identifier(k) for k in row.pool.order[field][:5]],
        )
        receipts[index] = record
        label = _approve(inbox, owner, record, next(iter(row.gold)), "displayed")
        releases.append(label)
        approved[index] = replace(row, gold=frozenset((int(label.source),)))
        if n % 200 == 0:
            print(held, "confirmed", n, flush=True)
    tasks = _tasks(approved, field, workers, receipts)
    start = perf_counter_ns()
    batch = owner.review_queue(tasks)
    duration = elapsed(start)
    blocked = owner.review_queue([{**t, "authorized": list(t["receipt"].shown)} for t in tasks])
    check(not blocked and len(batch) == review_queue.LIMIT, "Invalid offer count")
    keys = {v.run_id: i for i, v in receipts.items()}
    offers = []
    for suggestion in batch:
        i = keys[suggestion.run_id]
        item = receipts[i]
        check(suggestion.actor == item.actor and suggestion.role == item.role
              and suggestion.source not in item.shown and suggestion.source in item.candidates,
              "Unauthorized review offer")
        offers.append(review_queue.Offer(i, int(suggestion.source), suggestion.score))
    edits, log = review_queue.evaluate(past, field, review_queue.queue(offers))
    overlap = selections(original["groups"]["shown"], log)
    for i, key in edits.items():
        label = _approve(inbox, owner, receipts[i], key, "extra")
        releases.append(label)
        approved[i] = replace(approved[i], gold=frozenset((int(label.source),)))
    orders, model = learn(list(approved.values()), [r.pool for r in targets])
    marks = [{"id": v.cognition_id, "review": v.review_id, "missed": v.missed}
             for v in releases]
    for j, v in enumerate(releases):
        engine.review(object_type="cognition", object_id=v.cognition_id, reviewer="sim_owner",
                      decision="quarantine", event_id=f"stop-{j}")
    for r in receipts.values():
        check(not inbox.approved(r, authorized=list(r.candidates)), "Unretired feedback")
    print(held, "withdrawn", len(marks), flush=True)
    return orders, {"history": len(approved), "queue": log, "overlap": overlap, "proofs": marks,
                    "retired": len(marks), "unauthorized": len(blocked), "us": duration,
                    "artifact": model["artifact"]}


def gate(base: Row, candidate: Row, hits: int, reviews: int, illegal: int) -> bool:
    return (illegal == 0 and reviews > 0 and hits / reviews >= 0.7
            and candidate["all5"] + 1e-12 >= base["all5"] + 0.03
            and candidate["recall5"] >= base["recall5"])


def replay(data: Row, original: Row, prior: Row) -> Row:
    check(data["protocol"] == "sdk-peer-1" and data["source"] == NAME
          and data["review"] == hash_value(prior) and len(data["log"]) == FOLDS, "Wrong setup")
    source = original["studies"][NAME]["rows"]
    plans = original["summary"][NAME]["selection"]
    passed = retired = overlap = unauthorized = reviews = histories = 0
    evidence = set()
    for held, row in enumerate(data["log"]):
        _, workers, _, _ = crossfit(held)
        past = [r for r in source if r["fold"] in workers]
        field = plans[held]["fixed"]
        reference = prior["studies"][NAME]["log"][held]
        count = review_audit.validate("shown", past, field, row["queue"])
        common = selections(reference["groups"]["shown"], row["queue"])
        check(row["overlap"] == common and row["history"] == reference["count"]
              and len(row["proofs"]) == row["retired"] == row["history"] + count
              and row["us"] > 0 and row["unauthorized"] == 0 and len(row["artifact"]) == 64,
              "Different queue or release")
        for i, receipt in enumerate(row["proofs"]):
            check(receipt["id"] not in evidence and receipt["review"]
                  and receipt["missed"] is (i >= row["history"]), "Incorrect training proof")
            evidence.add(receipt["id"])
        passed += count
        retired += row["retired"]
        overlap += common
        unauthorized += row["unauthorized"]
        reviews += len(row["queue"])
        histories += row["history"]
    rows = [{**r, "positions": {"sdk": p, "visible": old["visible"]}}
            for r, p, old in zip(source, data["positions"], prior["studies"][NAME]["positions"],
                                 strict=True)]
    base, candidate = score_rows(rows, "visible"), score_rows(rows, "sdk")
    return {"base": base, "sdk": candidate, "used": passed, "reviews": reviews, "overlap": overlap,
            "retired": retired, "history": histories, "unauthorized": unauthorized,
            "changes": review_audit._changes(rows, "sdk"),
            "signal": gate(base, candidate, passed, reviews, unauthorized)}


def lookup_change(baseline: Row, indexed: Row) -> Row:
    """Compare two fully validated runs. Only identifiers and durations may change."""
    check(baseline["summary"] == indexed["summary"] and not indexed["summary"]["unauthorized"]
          and baseline["positions"] == indexed["positions"]
          and len(baseline["log"]) == len(indexed["log"]) == FOLDS, "Inconsistent SDK results")
    ratios = []

    def fixed(record: Row) -> Row:
        check(type(record["us"]) is int and record["us"] > 0, "Invalid queue timing")
        return {**{k: v for k, v in record.items() if k not in ("proofs", "us")},
                "types": [r["missed"] for r in record["proofs"]]}

    for old, new in zip(baseline["log"], indexed["log"], strict=True):
        check(fixed(old) == fixed(new), "Different tasks, decisions or model")
        ratios.append(old["us"] / new["us"])
    typical = median(ratios)
    return {"ratios": ratios, "median": typical, "signal": min(ratios) > 1 and typical >= 2}


def capture(root: Path, folder: Path, original: Row, previous: Row) -> Row:
    entries = load_inputs(root, NAME, json.loads(BASELINE.read_bytes())["datasets"][NAME])
    positions = [[] for _ in entries]
    audit = []
    for held in range(FOLDS):
        _, workers, _, _ = crossfit(held)
        indices = [i for i, r in enumerate(entries) if r.fold == held]
        history = [r for r in entries if r.fold in workers]
        field = original["summary"][NAME]["selection"][held]["fixed"]
        old = previous["studies"][NAME]["log"][held]
        orders, report = _run(folder, held, history, field, workers,
                              [entries[i] for i in indices], old)
        for idx, order in zip(indices, orders, strict=True):
            positions[idx] = [p for p, doc in enumerate(order, 1) if doc in entries[idx].gold]
        audit.append(report)
        save(folder / f"round-{held}.json", report)
    return {"protocol": "sdk-peer-1", "source": NAME, "review": hash_value(previous),
            "positions": positions, "log": audit}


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
        data = capture(args.root, folder, original, prior)
        data["summary"] = replay(data, original, prior)
        save(folder / "peer.json", data)
    result = replay(data, original, prior)
    check(result == data["summary"], "Changed peer trial")
    print(result)


if __name__ == "__main__":
    main()
