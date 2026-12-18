"""Replayable semantic matching of conditional text, without a label-aware router."""

import argparse
import json
import time
from collections.abc import Mapping
from itertools import permutations
from pathlib import Path
from uuid import uuid4

from benchmark.calibration import PLACEBO
from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import BANK, Row, public
from scripts.value.memory import corpus, verify
from scripts.value.routing import Vector, advise, clauses, cosine, unit

BGE = "ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c"
RecordKey = tuple[str, int]
STRATEGIES = ("raw", "whole", "nearest", "pair", "confident")


def material(cases: list[Row]) -> dict[str, list[str]]:
    bodies = [c["correction"] for c in cases] + [PLACEBO]
    return {
        "documents": bodies, "clauses": sorted({s for body in bodies for s in clauses(body)}),
        "actions": sorted({a for c in cases for k in ("actions", "far_actions")
                           for a in c[k].values()}),
        "question": [p["task"] for c in cases for p in c["probes"]],
    }


def _menu(case: Row, i: int) -> dict[str, str]:
    return {text: key for key, text in case["actions" if i < 2 else "far_actions"].items()}


def _route(question: str, actions: dict[str, str], vectors: Mapping[str, Vector],
           advice: str | None) -> Row:
    baseline = advise(question, list(actions), advice, vectors)
    for perm in permutations(actions):
        check(advise(question, perm, advice, vectors) == baseline, "Display order changed decision")
    return {arm: actions[pick] if pick is not None else None for arm, pick in baseline.items()}


def evaluate_routes(cases: list[Row], vectors: Mapping[str, Vector],
                    shared: Mapping[RecordKey, str | None]) -> list[Row]:
    docs = corpus(cases)
    rows = []
    for case in cases:
        for i, probe in enumerate(case["probes"]):
            question, options = probe["task"], _menu(case, i)
            top = max(sorted(docs), key=lambda k: cosine(vectors[question], vectors[docs[k]]))
            picked = shared[case["id"], i]
            check(picked is None or picked in docs, "Unknown shared result")
            rows.append({
                "id": case["id"], "i": i, "cosine_id": top, "memory_id": picked,
                "one": _route(question, options, vectors, case["correction"]),
                "mixed": _route(question, options, vectors, docs[picked] if picked else None),
                "placebo": _route(question, options, vectors, PLACEBO),
            })
    return rows


def summarize(cases: list[Row], rows: list[Row], group: str, arm: str) -> dict[str, int]:
    lookup = {(r["id"], r["i"]): r[group][arm] for r in rows}
    check(len(rows) == len(lookup) == 4 * len(cases), "Incomplete public cohort")
    transfer = exception = repeated = misapplied = deferred = stable = both = 0
    for case in cases:
        passed = []
        for index, probe in enumerate(case["probes"]):
            key = case["id"], index
            check(key in lookup, "Unexpected task")
            action, gold = lookup[key], probe["gold"]
            check(action is None or action in case["actions"], "Unexpected action")
            deferred += action is None
            passed.append(action == gold)
            if gold == case["target"]:
                transfer += action == gold
                repeated += action == case["default"]
            else:
                exception += action == gold
                misapplied += action == case["target"]
        both += int(all(passed[:2])) + int(all(passed[2:]))
        stable += all(passed)
    correct = transfer + exception
    return {"correct": correct, "transfer": transfer, "exception": exception,
            "repeated": repeated, "misapplied": misapplied, "stable_rules": stable,
            "both": both, "deferred": deferred, "wrong": len(rows) - correct - deferred}


def vectors_from(cases: list[Row], evidence: Row) -> dict[str, Vector]:
    items = {s for values in material(cases).values() for s in values}
    check(evidence["bank"] == BANK and evidence["encoder"] == BGE, "Wrong source")
    return decode_features(items, evidence["features"])


def decode_features(items: set[str], features: Row) -> dict[str, Vector]:
    check(set(features) == {hash_value(text) for text in items}, "Incomplete features")
    result: dict[str, Vector] = {}
    for text in items:
        row = features[hash_value(text)]
        coords = row["ppm"]
        check(len(coords) == 512 and all(type(i) is int and abs(i) <= 1000000 for i in coords)
              and type(row["tokens"]) is int and 0 < row["tokens"] <= 512
              and type(row["us"]) is int and row["us"] > 0, "Embedding record")
        result[text] = unit(coords)
    return result


def score(evidence: Row) -> Row:
    cases = public()
    memory = evidence["memory"]
    summary = verify(cases, memory)
    shared = {(r["id"], r["i"]): r["joint"]["key"] for r in memory["rows"]}
    vectors = vectors_from(cases, evidence)
    routes = evaluate_routes(cases, vectors, shared)
    results = {scope: {a: summarize(cases, routes, scope, a) for a in STRATEGIES}
               for scope in ("one", "mixed", "placebo")}
    costs = {}
    for group, texts in material(cases).items():
        entries = [evidence["features"][hash_value(t)] for t in texts]
        costs[group] = {"count": len(entries), "us": sum(r["us"] for r in entries),
                        "tokens": sum(r["tokens"] for r in entries)}
    return {"summary": results, "routes": routes, "retrieval": summary, "costs": costs,
            "cosine_hit": sum(r["cosine_id"] == r["id"] for r in routes),
            "agreement": sum(r["cosine_id"] == r["memory_id"] for r in routes)}


def collect(runtime: Path, weights: Path, out: Path) -> Row:
    from importlib.metadata import version

    from benchmark.memory_arm import LocalMemory
    from scripts.value.encoder import encoder, features
    from scripts.value.memory import lookup

    folder = out / uuid4().hex
    folder.mkdir(parents=True)
    print(folder, flush=True)
    cases = public()
    packages = {key: version(key) for key in ("mem0ai", "qdrant-client")}
    check(packages == {"mem0ai": "1.0.11", "qdrant-client": "1.20.1"}, "Unexpected store")
    with encoder(runtime, weights, folder, BGE) as client:
        store = LocalMemory(folder, client)
        try:
            shared = lookup(cases, store)
        finally:
            store.close()
        data = features(client, [s for seq in material(cases).values() for s in seq])
    report: Row = {"bank": BANK, "encoder": BGE, "versions": packages,
                   "features": data, "memory": shared}
    vectors = vectors_from(cases, report)
    durations = []
    for case in cases:
        for i, probe in enumerate(case["probes"]):
            labels = tuple(_menu(case, i))
            start = time.perf_counter_ns()
            advise(probe["task"], labels, case["correction"], vectors)
            durations.append(max(1, (time.perf_counter_ns() - start) // 1000))
    report["match_us"] = durations
    report["score"] = score(report)
    with (folder / "semantic.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(canonical(report) + "\n")
    return report["score"]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--out", type=Path, default=Path("data/value-encoder"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--bge", type=Path)
    args = cli.parse_args()
    if args.replay:
        evidence = json.loads(args.replay.read_bytes())
        result = score(evidence)
        check(result == evidence["score"], "Semantic replay failed")
    else:
        result = collect(args.runtime, args.bge, args.out)
    print(canonical({k: v for k, v in result.items() if k != "routes"}))


if __name__ == "__main__":
    main()
